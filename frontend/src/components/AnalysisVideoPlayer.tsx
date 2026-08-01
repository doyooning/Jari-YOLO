"use client";

import { useEffect, useRef, useState } from "react";
import { videoUrl } from "@/lib/api";

interface Props {
  sourceId: string;
  videoFileName: string | null;
  hasVideo: boolean;
  durationSeconds: number;
  onTimeChange: (seconds: number) => void;
}

function formatTime(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60);
  return `${m}:${s.toString().padStart(2, "0")}`;
}

/**
 * Colab 이 만든 바운딩 박스 영상을 재생하고, 재생 위치를 상위로 올려 준다.
 * 영상이 아직 등록되지 않은 경우에는 타임라인 스크러버로 대체해
 * 상태 판단 결과만이라도 확인할 수 있게 한다.
 */
export default function AnalysisVideoPlayer({
  sourceId,
  videoFileName,
  hasVideo,
  durationSeconds,
  onTimeChange,
}: Props) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const [videoFailed, setVideoFailed] = useState(false);
  const [scrubTime, setScrubTime] = useState(0);
  const [scrubPlaying, setScrubPlaying] = useState(false);

  const showFallback = !hasVideo || videoFailed;

  // 카메라를 바꾸면 처음부터 다시 본다.
  useEffect(() => {
    setVideoFailed(false);
    setScrubTime(0);
    setScrubPlaying(false);
    onTimeChange(0);
    // onTimeChange 는 상위에서 useCallback 으로 고정되어 있다.
  }, [sourceId, onTimeChange]);

  // 영상이 없을 때의 가상 재생 (0.25초 간격으로 진행)
  useEffect(() => {
    if (!showFallback || !scrubPlaying) return;
    const id = window.setInterval(() => {
      setScrubTime((prev) => {
        const next = prev + 0.25;
        if (next >= durationSeconds) {
          setScrubPlaying(false);
          return durationSeconds;
        }
        return next;
      });
    }, 250);
    return () => window.clearInterval(id);
  }, [showFallback, scrubPlaying, durationSeconds]);

  useEffect(() => {
    if (showFallback) onTimeChange(scrubTime);
  }, [showFallback, scrubTime, onTimeChange]);

  if (showFallback) {
    return (
      <div className="overflow-hidden rounded-2xl border border-slate-700 bg-slate-900/60">
        <div className="flex aspect-video flex-col items-center justify-center gap-2 bg-slate-950/60 px-6 text-center">
          <p className="text-sm font-medium text-slate-300">
            분석 영상이 등록되지 않았습니다
          </p>
          <p className="max-w-md text-xs leading-relaxed text-slate-500">
            Colab 결과 영상을{" "}
            <code className="rounded bg-slate-800 px-1 py-0.5 text-slate-300">
              POST /api/sources/{sourceId}/assets
            </code>{" "}
            로 등록하면 여기에 재생됩니다. 아래 스크러버로 탐지 JSON 기반 상태
            변화는 지금도 확인할 수 있습니다.
          </p>
        </div>
        <div className="flex items-center gap-3 border-t border-slate-800 px-4 py-3">
          <button
            onClick={() => setScrubPlaying((p) => !p)}
            className="rounded-lg bg-sky-500/20 px-3 py-1.5 text-sm font-medium text-sky-200 ring-1 ring-sky-500/40 hover:bg-sky-500/30"
          >
            {scrubPlaying ? "일시정지" : "재생"}
          </button>
          <input
            type="range"
            min={0}
            max={Math.max(durationSeconds, 1)}
            step={0.5}
            value={scrubTime}
            onChange={(e) => {
              setScrubPlaying(false);
              setScrubTime(Number(e.target.value));
            }}
            className="h-1 flex-1 cursor-pointer accent-sky-400"
            aria-label="재생 위치"
          />
          <span className="w-20 text-right font-mono text-xs text-slate-400">
            {formatTime(scrubTime)} / {formatTime(durationSeconds)}
          </span>
        </div>
      </div>
    );
  }

  return (
    // 세로(9:16) 영상이라 고정 비율 박스를 쓰지 않는다.
    // 높이만 제한하고 영상 자체 비율을 유지해 가운데 정렬한다.
    <div className="flex justify-center overflow-hidden rounded-2xl border border-slate-700 bg-black">
      <video
        ref={videoRef}
        src={videoUrl(sourceId, videoFileName)}
        controls
        playsInline
        preload="metadata"
        className="max-h-[72vh] w-auto max-w-full"
        onTimeUpdate={(e) => onTimeChange(e.currentTarget.currentTime)}
        onSeeked={(e) => onTimeChange(e.currentTarget.currentTime)}
        onError={() => setVideoFailed(true)}
      />
    </div>
  );
}
