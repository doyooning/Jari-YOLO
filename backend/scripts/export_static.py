"""Vercel 배포용 정적 데이터 내보내기.

Vercel 에는 Next.js 프론트만 올리고 FastAPI 는 띄우지 않는다.
이 스크립트가 백엔드 로직을 한 번 실행해서 결과를 frontend/public/static 에 굽는다.

    python scripts/export_static.py

생성물:
    frontend/public/static/sources.json
    frontend/public/static/{sourceId}.timeline.json
    frontend/public/static/{sourceId}.mp4        (등록된 분석 영상 복사본)

프론트는 NEXT_PUBLIC_API_URL 이 비어 있으면 이 파일들을 사용한다.
ROI 나 상태 규칙을 바꾼 뒤에는 이 스크립트를 다시 실행해야 배포본에 반영된다.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import BACKEND_DIR, get_source, load_settings, load_sources  # noqa: E402
from app.services import asset_store  # noqa: E402
from app.services.detection_loader import DetectionLoadError, load_document  # noqa: E402
from app.services.timeline_builder import build_timeline, uncertain_timeline  # noqa: E402

STATIC_DIR = BACKEND_DIR.parent / "frontend" / "public" / "static"

# 영상 파일이 너무 크면 Vercel(및 git) 에 부담이 되므로 경고만 띄운다.
SIZE_WARN_MB = 40


def _encode_for_web(src: Path, dst: Path, max_height: int) -> None:
    """웹 배포용으로 다시 인코딩한다(H.264 + faststart, 높이 제한).

    화면에서는 최대 72vh 정도로만 보여 주므로 원본 해상도를 그대로 올릴 필요가 없다.
    ffmpeg 은 imageio-ffmpeg 패키지에 포함된 바이너리를 쓴다.
    """
    import imageio_ffmpeg

    subprocess.run(
        [
            imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error",
            "-i", str(src),
            # 원본이 이미 작으면 키우지 않는다
            "-vf", f"scale=-2:'min({max_height},ih)'",
            "-vcodec", "libx264", "-pix_fmt", "yuv420p",
            "-crf", "24", "-preset", "slow",
            "-movflags", "+faststart",
            "-an",  # 발표용이라 음성은 뺀다
            str(dst),
        ],
        check=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Vercel 배포용 정적 데이터 내보내기")
    parser.add_argument(
        "--max-height",
        type=int,
        default=0,
        help="영상을 이 높이로 줄여 다시 인코딩한다(0이면 원본 그대로 복사). 예: 960",
    )
    args = parser.parse_args()

    STATIC_DIR.mkdir(parents=True, exist_ok=True)
    settings = load_settings()
    source_summaries = []

    for source in load_sources():
        assets = asset_store.get_assets(source.sourceId)

        # 1) 영상 복사
        static_video_name: str | None = None
        if assets.has_video and assets.videoPath is not None:
            before_mb = assets.videoPath.stat().st_size / (1024 * 1024)
            if args.max_height > 0:
                static_video_name = f"{source.sourceId}.mp4"
                target = STATIC_DIR / static_video_name
                _encode_for_web(assets.videoPath, target, args.max_height)
                size_mb = target.stat().st_size / (1024 * 1024)
                print(
                    f"  영상 인코딩: {target.name} "
                    f"({before_mb:.1f} MB → {size_mb:.1f} MB, 높이 {args.max_height}px)"
                )
            else:
                static_video_name = f"{source.sourceId}{assets.videoPath.suffix}"
                target = STATIC_DIR / static_video_name
                shutil.copyfile(assets.videoPath, target)
                size_mb = target.stat().st_size / (1024 * 1024)
                print(f"  영상 복사: {target.name} ({size_mb:.1f} MB)")
            if size_mb > SIZE_WARN_MB:
                print(
                    f"  ! {target.name} 이 {size_mb:.0f}MB 입니다. "
                    "Vercel 저장소에 올리기 전에 해상도/길이를 줄이는 걸 권합니다."
                )

        # 2) 타임라인 계산
        if assets.has_detections and assets.detectionsPath is not None:
            try:
                doc = load_document(assets.detectionsPath)
                timeline = build_timeline(doc, source, settings, static_video_name)
            except DetectionLoadError as exc:
                timeline = uncertain_timeline(source, str(exc), static_video_name)
        else:
            timeline = uncertain_timeline(
                source, "탐지 JSON 이 등록되지 않았습니다", static_video_name
            )

        timeline_path = STATIC_DIR / f"{source.sourceId}.timeline.json"
        timeline_path.write_text(
            timeline.model_dump_json(indent=2), encoding="utf-8"
        )
        print(f"  타임라인: {timeline_path.name} (샘플 {len(timeline.samples)}개)")

        # 3) /api/sources 와 동일한 형태의 목록
        source_summaries.append(
            {
                "sourceId": source.sourceId,
                "sourceName": source.sourceName,
                "width": source.width,
                "height": source.height,
                "tables": [
                    {"tableId": t.tableId, "name": t.name, "hasRoi": t.has_roi}
                    for t in source.tables
                ],
                "hasVideo": static_video_name is not None,
                "hasDetections": assets.has_detections,
                "videoFileName": static_video_name,
            }
        )

    (STATIC_DIR / "sources.json").write_text(
        json.dumps(source_summaries, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"\n완료: {STATIC_DIR}")


if __name__ == "__main__":
    main()
