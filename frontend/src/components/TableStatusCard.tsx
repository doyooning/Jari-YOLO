"use client";

import { STATUS_STYLES, type TableStateOut } from "@/types/analysis";

interface Props {
  table: TableStateOut;
}

export default function TableStatusCard({ table }: Props) {
  const style = STATUS_STYLES[table.status];
  const smoothed = table.rawStatus !== table.status;

  return (
    <article
      className={`rounded-2xl border p-5 transition-colors ${style.card}`}
    >
      <header className="flex items-start justify-between gap-3">
        <h3 className="text-base font-semibold text-slate-100">{table.name}</h3>
        <span
          className={`inline-flex shrink-0 items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ring-1 ${style.badge}`}
        >
          <span className={`h-1.5 w-1.5 rounded-full ${style.dot}`} />
          {table.statusLabel}
        </span>
      </header>

      <dl className="mt-4 space-y-2 text-sm">
        <div className="flex gap-2">
          <dt className="w-20 shrink-0 text-slate-500">감지 객체</dt>
          <dd className="text-slate-200">
            {table.objectLabels.length > 0 ? (
              <span className="flex flex-wrap gap-1.5">
                {table.objectLabels.map((label, i) => (
                  <span
                    key={`${label}-${i}`}
                    className="rounded-md bg-slate-800/80 px-2 py-0.5 text-xs text-slate-300"
                  >
                    {label}
                  </span>
                ))}
              </span>
            ) : (
              <span className="text-slate-500">없음</span>
            )}
          </dd>
        </div>

        {table.personCount > 0 && (
          <div className="flex gap-2">
            <dt className="w-20 shrink-0 text-slate-500">인원</dt>
            <dd className="text-slate-200">{table.personCount}명</dd>
          </div>
        )}

        {table.reason && (
          <div className="flex gap-2">
            <dt className="w-20 shrink-0 text-slate-500">사유</dt>
            <dd className="text-slate-400">{table.reason}</dd>
          </div>
        )}
      </dl>

      {smoothed && (
        <p className="mt-3 border-t border-slate-700/50 pt-3 text-xs text-slate-500">
          이 시점 탐지만 보면{" "}
          <span className="text-slate-400">
            {STATUS_STYLES[table.rawStatus].label}
          </span>
          , 최근 결과 투표로 보정됨
        </p>
      )}
    </article>
  );
}
