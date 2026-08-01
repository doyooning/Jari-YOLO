"""ROI가 실제 영상 위 어디에 그려지는지 확인용 이미지 생성.

등록된 분석 영상에서 프레임을 뽑아 sources.json 의 objectZone/seatZone 을 겹쳐 그린다.
탐지 JSON의 객체 중심점도 함께 찍어 주므로, 어떤 객체가 어느 영역에 들어가는지 눈으로 확인할 수 있다.

    python scripts/render_roi_overlay.py camera-b --times 5 15 25
    python scripts/render_roi_overlay.py camera-a --times 10 40 70 --out ../tmp_check

ffmpeg 은 imageio-ffmpeg 패키지에 포함된 바이너리를 쓴다(별도 설치 불필요).
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PIL import Image, ImageDraw  # noqa: E402

from app.core.config import UPLOAD_DIR, get_source, load_settings  # noqa: E402
from app.services.asset_store import get_assets  # noqa: E402
from app.services.detection_loader import load_document  # noqa: E402

OBJECT_COLOR = (251, 191, 36)   # 노랑
SEAT_COLOR = (56, 189, 248)     # 하늘
CLASS_COLOR = {
    "person": (244, 114, 182),
    "cup": (34, 197, 94),
    "dish": (34, 197, 94),
    "bag": (168, 85, 247),
    "laptop": (250, 204, 21),
    "book": (250, 204, 21),
}


def ffmpeg_exe() -> str:
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


def grab_frame(video: Path, seconds: float, out_png: Path) -> None:
    subprocess.run(
        [ffmpeg_exe(), "-y", "-loglevel", "error", "-ss", str(seconds),
         "-i", str(video), "-frames:v", "1", str(out_png)],
        check=True,
    )


def render(source_id: str, times: list[float], out_dir: Path) -> list[Path]:
    source = get_source(source_id)
    if source is None:
        raise SystemExit(f"알 수 없는 카메라: {source_id}")

    assets = get_assets(source_id)
    if not assets.has_video or assets.videoPath is None:
        raise SystemExit(f"{source_id} 에 등록된 영상이 없습니다")

    settings = load_settings()
    doc = None
    detections_path = UPLOAD_DIR / source_id / "detections.json"
    if detections_path.exists():
        doc = load_document(detections_path)

    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    with tempfile.TemporaryDirectory() as tmp:
        for t in times:
            raw = Path(tmp) / f"{source_id}_{t}.png"
            grab_frame(assets.videoPath, t, raw)
            img = Image.open(raw).convert("RGB")
            draw = ImageDraw.Draw(img, "RGBA")

            for table in source.tables:
                for zone, color, tag in (
                    (table.objectZone, OBJECT_COLOR, "obj"),
                    (table.seatZone, SEAT_COLOR, "seat"),
                ):
                    if len(zone) < 3:
                        continue
                    pts = [(float(x), float(y)) for x, y in zone]
                    draw.polygon(pts, fill=color + (40,), outline=color + (255,), width=4)
                    draw.text((pts[0][0] + 6, pts[0][1] + 4),
                              f"T{table.tableId} {tag}", fill=color + (255,))

            # 해당 시점에 가장 가까운 탐지 결과의 객체 중심점
            if doc is not None:
                frame = min(doc.frames, key=lambda f: abs(f.timeSeconds - t))
                for det in frame.detections:
                    if det.confidence < settings.minConfidence:
                        continue
                    cx, cy = det.bbox.center
                    col = CLASS_COLOR.get(det.className, (255, 255, 255))
                    r = 9
                    draw.ellipse([cx - r, cy - r, cx + r, cy + r],
                                 fill=col + (255,), outline=(0, 0, 0, 255), width=2)
                    draw.text((cx + 12, cy - 8), det.className, fill=col + (255,))

            # 세로 영상이라 절반으로 줄여서 저장
            img = img.resize((img.width // 2, img.height // 2), Image.LANCZOS)
            out = out_dir / f"{source_id}_t{t:g}.png"
            img.save(out)
            written.append(out)
            print(f"생성: {out}")

    return written


def main() -> None:
    ap = argparse.ArgumentParser(description="ROI 오버레이 이미지 생성")
    ap.add_argument("source_id")
    ap.add_argument("--times", type=float, nargs="+", required=True)
    ap.add_argument("--out", type=Path, default=Path("data/processed/roi_check"))
    args = ap.parse_args()
    render(args.source_id, args.times, args.out)


if __name__ == "__main__":
    main()
