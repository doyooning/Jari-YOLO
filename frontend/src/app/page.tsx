"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import AnalysisVideoPlayer from "@/components/AnalysisVideoPlayer";
import SourceTabs from "@/components/SourceTabs";
import TableStatusCard from "@/components/TableStatusCard";
import { apiBase, fetchSources, fetchTimeline, sampleAt } from "@/lib/api";
import type { SourceOut, TimelineOut } from "@/types/analysis";

export default function Home() {
  const [sources, setSources] = useState<SourceOut[]>([]);
  const [selectedId, setSelectedId] = useState<string>("");
  const [timeline, setTimeline] = useState<TimelineOut | null>(null);
  const [currentTime, setCurrentTime] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  // 서버 렌더링 시점에는 localStorage/쿼리를 볼 수 없으므로 마운트 후에 확정한다.
  const [base, setBase] = useState<string | null>(null);

  useEffect(() => {
    setBase(apiBase());
  }, []);

  useEffect(() => {
    let cancelled = false;
    fetchSources()
      .then((data) => {
        if (cancelled) return;
        setSources(data);
        setSelectedId((prev) => prev || data[0]?.sourceId || "");
      })
      .catch((e: Error) => !cancelled && setError(e.message))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!selectedId) return;
    let cancelled = false;
    setTimeline(null);
    fetchTimeline(selectedId)
      .then((data) => !cancelled && setTimeline(data))
      .catch((e: Error) => !cancelled && setError(e.message));
    return () => {
      cancelled = true;
    };
  }, [selectedId]);

  const selectedSource = sources.find((s) => s.sourceId === selectedId) ?? null;

  // 영상 재생 위치에 가장 가까운 이전 탐지 결과를 사용한다.
  const currentSample = useMemo(
    () => (timeline ? sampleAt(timeline.samples, currentTime) : null),
    [timeline, currentTime]
  );

  const handleTimeChange = useCallback((seconds: number) => {
    setCurrentTime(seconds);
  }, []);

  return (
    <main className="mx-auto max-w-6xl px-6 py-10">
      <header className="mb-8">
        <h1 className="text-2xl font-bold tracking-tight text-slate-50">
          자리<span className="text-sky-400">YOLO</span>
        </h1>
        <p className="mt-1.5 text-sm text-slate-400">
          YOLO 분석 영상의 프레임별 탐지 결과를 테이블 ROI에 매핑해 카페 테이블
          이용 상태를 판단합니다.
        </p>
        {base !== null && (
          <p className="mt-2 inline-block rounded-md bg-slate-800/60 px-2 py-1 font-mono text-xs text-slate-400">
            {base ? `라이브 API · ${base}` : "정적 데이터 모드"}
          </p>
        )}
      </header>

      {error && (
        <div className="mb-6 rounded-xl border border-rose-500/40 bg-rose-950/30 p-4 text-sm text-rose-200">
          데이터를 불러오지 못했습니다: {error}
        </div>
      )}

      {loading && <p className="text-sm text-slate-500">불러오는 중…</p>}

      {sources.length > 0 && (
        <SourceTabs
          sources={sources}
          selectedId={selectedId}
          onSelect={setSelectedId}
        />
      )}

      {selectedSource && (
        <div className="mt-6 grid gap-6 lg:grid-cols-[minmax(0,1fr)_360px]">
          <section>
            <AnalysisVideoPlayer
              sourceId={selectedSource.sourceId}
              videoFileName={selectedSource.videoFileName}
              hasVideo={selectedSource.hasVideo}
              durationSeconds={timeline?.durationSeconds ?? 0}
              onTimeChange={handleTimeChange}
            />

            {timeline && timeline.warnings.length > 0 && (
              <ul className="mt-3 space-y-1">
                {timeline.warnings.map((w, i) => (
                  <li
                    key={i}
                    className="rounded-lg border border-amber-500/30 bg-amber-950/20 px-3 py-2 text-xs text-amber-200"
                  >
                    {w}
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section>
            <div className="mb-3 flex items-baseline justify-between">
              <h2 className="text-sm font-semibold text-slate-300">
                테이블 상태
              </h2>
              <span className="font-mono text-xs text-slate-500">
                {currentSample
                  ? `t = ${currentSample.timeSeconds.toFixed(1)}s`
                  : "—"}
              </span>
            </div>

            <div className="space-y-3">
              {currentSample ? (
                currentSample.tables.map((table) => (
                  <TableStatusCard key={table.tableId} table={table} />
                ))
              ) : (
                <p className="text-sm text-slate-500">
                  {timeline ? "표시할 탐지 결과가 없습니다." : "불러오는 중…"}
                </p>
              )}
            </div>
          </section>
        </div>
      )}
    </main>
  );
}
