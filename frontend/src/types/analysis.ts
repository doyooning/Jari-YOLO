export type TableStatus =
  | "AVAILABLE"
  | "OCCUPIED"
  | "BELONGINGS_ONLY"
  | "UNCERTAIN";

export interface TableConfigOut {
  tableId: number;
  name: string;
  hasRoi: boolean;
}

export interface SourceOut {
  sourceId: string;
  sourceName: string;
  width: number;
  height: number;
  tables: TableConfigOut[];
  hasVideo: boolean;
  hasDetections: boolean;
  videoFileName: string | null;
}

export interface TableStateOut {
  tableId: number;
  name: string;
  status: TableStatus;
  statusLabel: string;
  /** 보정 전, 그 시점 탐지만으로 판단한 상태 */
  rawStatus: TableStatus;
  objects: string[];
  objectLabels: string[];
  personCount: number;
  reason: string | null;
}

export interface TimelineSample {
  timeSeconds: number;
  frameIndex: number;
  tables: TableStateOut[];
}

export interface TimelineOut {
  sourceId: string;
  sourceName: string;
  width: number;
  height: number;
  fps: number;
  durationSeconds: number;
  videoFileName: string | null;
  warnings: string[];
  samples: TimelineSample[];
}

export const STATUS_STYLES: Record<
  TableStatus,
  { label: string; badge: string; card: string; dot: string }
> = {
  OCCUPIED: {
    label: "이용 중",
    badge: "bg-rose-500/15 text-rose-300 ring-rose-500/30",
    card: "border-rose-500/40 bg-rose-950/20",
    dot: "bg-rose-400",
  },
  BELONGINGS_ONLY: {
    label: "소지품만 있음",
    badge: "bg-amber-500/15 text-amber-300 ring-amber-500/30",
    card: "border-amber-500/40 bg-amber-950/20",
    dot: "bg-amber-400",
  },
  AVAILABLE: {
    label: "이용 가능",
    badge: "bg-emerald-500/15 text-emerald-300 ring-emerald-500/30",
    card: "border-emerald-500/40 bg-emerald-950/20",
    dot: "bg-emerald-400",
  },
  UNCERTAIN: {
    label: "판단 불가",
    badge: "bg-slate-500/15 text-slate-300 ring-slate-500/30",
    card: "border-slate-600/50 bg-slate-900/40",
    dot: "bg-slate-400",
  },
};
