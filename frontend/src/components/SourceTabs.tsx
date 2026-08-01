"use client";

import type { SourceOut } from "@/types/analysis";

interface Props {
  sources: SourceOut[];
  selectedId: string;
  onSelect: (sourceId: string) => void;
}

export default function SourceTabs({ sources, selectedId, onSelect }: Props) {
  return (
    <div className="flex flex-wrap gap-2" role="tablist" aria-label="카메라 선택">
      {sources.map((source) => {
        const active = source.sourceId === selectedId;
        const tableLabel = source.tables.map((t) => t.tableId).join(", ");
        return (
          <button
            key={source.sourceId}
            role="tab"
            aria-selected={active}
            onClick={() => onSelect(source.sourceId)}
            className={[
              "rounded-xl border px-4 py-3 text-left transition",
              active
                ? "border-sky-400/60 bg-sky-500/10 text-sky-100"
                : "border-slate-700 bg-slate-900/60 text-slate-300 hover:border-slate-500",
            ].join(" ")}
          >
            <div className="text-sm font-semibold">{source.sourceName}</div>
            <div className="mt-0.5 text-xs text-slate-400">
              테이블 {tableLabel}
            </div>
          </button>
        );
      })}
    </div>
  );
}
