import type { SourceOut, TimelineOut, TimelineSample } from "@/types/analysis";

/**
 * NEXT_PUBLIC_API_URL 이 설정되어 있으면 FastAPI 를 호출한다.
 * 설정되어 있지 않으면 public/static 에 미리 내보낸 JSON 을 사용한다.
 * (Vercel 배포처럼 백엔드를 띄우지 않는 환경용 — backend/scripts/export_static.py 로 생성)
 */
export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "").replace(/\/$/, "");

export const usingLiveApi = API_URL.length > 0;

async function getJson<T>(path: string): Promise<T> {
  const res = await fetch(path, { cache: "no-store" });
  if (!res.ok) {
    throw new Error(`${path} 요청 실패 (${res.status})`);
  }
  return (await res.json()) as T;
}

export function fetchSources(): Promise<SourceOut[]> {
  return getJson<SourceOut[]>(
    usingLiveApi ? `${API_URL}/api/sources` : "/static/sources.json"
  );
}

export function fetchTimeline(sourceId: string): Promise<TimelineOut> {
  return getJson<TimelineOut>(
    usingLiveApi
      ? `${API_URL}/api/sources/${sourceId}/timeline`
      : `/static/${sourceId}.timeline.json`
  );
}

export function videoUrl(sourceId: string, videoFileName?: string | null): string {
  if (usingLiveApi) {
    return `${API_URL}/api/sources/${sourceId}/video`;
  }
  return `/static/${videoFileName ?? `${sourceId}.mp4`}`;
}

/**
 * 영상의 currentTime 에 해당하는 샘플을 고른다.
 * 가장 가까운 '이전' 탐지 결과를 사용한다 (아직 도달하지 않은 미래 결과는 쓰지 않는다).
 * samples 는 timeSeconds 오름차순 정렬이 보장되어 있어 이진 탐색이 가능하다.
 */
export function sampleAt(
  samples: TimelineSample[],
  currentTime: number
): TimelineSample | null {
  if (samples.length === 0) return null;
  if (currentTime < samples[0].timeSeconds) return samples[0];

  let low = 0;
  let high = samples.length - 1;
  let found = 0;
  while (low <= high) {
    const mid = (low + high) >> 1;
    if (samples[mid].timeSeconds <= currentTime) {
      found = mid;
      low = mid + 1;
    } else {
      high = mid - 1;
    }
  }
  return samples[found];
}
