"""데모용 샘플 탐지 JSON 생성기.

실제 Colab 결과가 준비되기 전에도 백엔드/프론트를 끝까지 돌려보기 위한 스크립트다.
YOLO 를 돌리지 않고, config/sources.json 의 ROI 안쪽에 들어가는 가짜 탐지 결과를 만든다.
순간 탐지 누락(드롭아웃)도 섞어 넣어 투표 보정이 동작하는지 확인할 수 있다.

실행:
    python scripts/make_sample_detections.py
결과:
    data/uploads/camera-a/detections.json
    data/uploads/camera-b/detections.json
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import UPLOAD_DIR, TableConfig, load_sources  # noqa: E402

DURATION_SECONDS = 60.0
SAMPLE_INTERVAL = 0.5
FPS = 30.0
DROPOUT_RATE = 0.12  # 한 시점에서 객체를 놓칠 확률

# (sourceId, tableId) -> [(시작초, 끝초, [클래스...]), ...]
SCENARIOS: dict[tuple[str, int], list[tuple[float, float, list[str]]]] = {
    ("camera-a", 1): [
        (0.0, 20.0, ["person", "cup", "laptop"]),
        (20.0, 35.0, ["cup"]),          # 자리 비웠지만 컵이 남음 → 여전히 이용 중
        (35.0, 60.0, []),               # 완전히 정리됨 → 이용 가능
    ],
    ("camera-a", 2): [
        (0.0, 15.0, ["bag", "laptop"]),  # 소지품만
        (15.0, 60.0, ["person", "laptop", "cup"]),
    ],
    ("camera-b", 2): [
        (0.0, 60.0, []),                 # 계속 빈 자리
    ],
    ("camera-b", 3): [
        (0.0, 30.0, ["bag", "book"]),
        (30.0, 60.0, ["person", "dish"]),
    ],
}


def polygon_center(points: list[tuple[float, float]]) -> tuple[float, float]:
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return sum(xs) / len(xs), sum(ys) / len(ys)


def object_bbox(table: TableConfig, index: int) -> dict:
    """objectZone 중심 근처에 물건 박스를 배치한다."""
    cx, cy = polygon_center(table.objectZone)
    offset_x = (index % 3 - 1) * 90
    offset_y = (index // 3) * 50 - 20
    cx += offset_x
    cy += offset_y
    return {"x1": cx - 35, "y1": cy - 30, "x2": cx + 35, "y2": cy + 30}


def person_bbox(table: TableConfig) -> dict:
    """seatZone 과 충분히 겹치도록 사람 박스를 배치한다."""
    cx, cy = polygon_center(table.seatZone)
    return {"x1": cx - 110, "y1": cy - 210, "x2": cx + 110, "y2": cy + 190}


def classes_at(source_id: str, table_id: int, t: float) -> list[str]:
    for start, end, names in SCENARIOS.get((source_id, table_id), []):
        if start <= t < end:
            return names
    return []


def build_document(source, rng: random.Random) -> dict:
    frames = []
    steps = int(DURATION_SECONDS / SAMPLE_INTERVAL)
    for i in range(steps):
        t = round(i * SAMPLE_INTERVAL, 2)
        detections = []
        for table in source.tables:
            names = classes_at(source.sourceId, table.tableId, t)
            obj_index = 0
            for name in names:
                if rng.random() < DROPOUT_RATE:
                    continue  # 순간 탐지 누락
                if name == "person":
                    bbox = person_bbox(table)
                else:
                    bbox = object_bbox(table, obj_index)
                    obj_index += 1
                detections.append(
                    {
                        "className": name,
                        "confidence": round(rng.uniform(0.62, 0.96), 2),
                        "bbox": bbox,
                    }
                )
        frames.append(
            {
                "frameIndex": int(t * FPS),
                "timeSeconds": t,
                "detections": detections,
            }
        )

    return {
        "sourceId": source.sourceId,
        "videoFileName": f"{source.sourceId.replace('-', '_')}_result.mp4",
        "width": source.width,
        "height": source.height,
        "fps": FPS,
        "frames": frames,
    }


def main() -> None:
    rng = random.Random(20260728)
    for source in load_sources():
        doc = build_document(source, rng)
        out_dir = UPLOAD_DIR / source.sourceId
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / "detections.json"
        out_path.write_text(
            json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"생성: {out_path}  (프레임 {len(doc['frames'])}개)")


if __name__ == "__main__":
    main()
