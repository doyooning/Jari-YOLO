import type { SourceOut, TimelineOut, TimelineSample } from "@/types/analysis";

/**
 * 데이터 출처는 두 가지다.
 *
 *  1. 라이브 API 모드 — FastAPI 를 직접 호출한다.
 *  2. 정적 모드 — public/static 에 미리 내보낸 JSON 을 읽는다.
 *     (backend/scripts/export_static.py 로 생성. 백엔드 없이 Vercel 만으로 동작)
 *
 * API 주소는 다음 순서로 정해진다.
 *
 *  1. 주소창의 `?api=` 쿼리 파라미터 (localStorage 에 저장되어 다음 방문에도 유지)
 *  2. 빌드 시 주입된 NEXT_PUBLIC_API_URL
 *  3. 둘 다 없으면 정적 모드
 *
 * NEXT_PUBLIC_* 는 **빌드 시점에 번들에 박히기 때문에**, 이미 배포된 Vercel 빌드의
 * 주소를 바꾸려면 재배포가 필요하다. `?api=` 는 재배포 없이 런타임에 바꾸기 위한 장치다.
 *
 *   https://<배포주소>/?api=http://localhost:8000   → 로컬 백엔드에 붙는다
 *   https://<배포주소>/?api=off                     → 정적 모드로 강제한다
 *   https://<배포주소>/?api=                        → 저장값을 지우고 빌드 기본값으로 되돌린다
 */
const STORAGE_KEY = "jari-yolo:apiUrl";

const BUILD_TIME_API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "").replace(
  /\/$/,
  ""
);

/** 현재 사용할 API 베이스 주소. 빈 문자열이면 정적 모드. */
export function apiBase(): string {
  if (typeof window === "undefined") return BUILD_TIME_API_URL;

  try {
    const override = new URLSearchParams(window.location.search).get("api");
    if (override !== null) {
      const cleaned = override.trim().replace(/\/$/, "");
      if (cleaned === "") {
        // ?api= → 저장된 값만 지우고 빌드 기본값으로 되돌린다
        window.localStorage.removeItem(STORAGE_KEY);
      } else {
        // ?api=off → 빌드 기본값이 있어도 정적 모드로 강제한다
        window.localStorage.setItem(STORAGE_KEY, cleaned);
      }
    }
    const stored = window.localStorage.getItem(STORAGE_KEY);
    if (stored === "off") return "";
    if (stored) return stored;
  } catch {
    // 시크릿 모드 등에서 localStorage 접근이 막히면 빌드 값으로 넘어간다.
  }

  return BUILD_TIME_API_URL;
}

export function isLiveApi(): boolean {
  return apiBase().length > 0;
}

async function getJson<T>(path: string): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, { cache: "no-store" });
  } catch (e) {
    // 로컬 백엔드가 꺼져 있거나 https→http 차단(Safari 등)인 경우가 대부분이다.
    throw new Error(
      `${path} 에 연결하지 못했습니다. 백엔드가 실행 중인지, ` +
        `브라우저가 http 요청을 막고 있지 않은지 확인하세요.`
    );
  }
  if (!res.ok) {
    throw new Error(`${path} 요청 실패 (${res.status})`);
  }
  return (await res.json()) as T;
}

export function fetchSources(): Promise<SourceOut[]> {
  const base = apiBase();
  return getJson<SourceOut[]>(
    base ? `${base}/api/sources` : "/static/sources.json"
  );
}

export function fetchTimeline(sourceId: string): Promise<TimelineOut> {
  const base = apiBase();
  return getJson<TimelineOut>(
    base
      ? `${base}/api/sources/${sourceId}/timeline`
      : `/static/${sourceId}.timeline.json`
  );
}

export function videoUrl(sourceId: string, videoFileName?: string | null): string {
  const base = apiBase();
  if (base) {
    return `${base}/api/sources/${sourceId}/video`;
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
