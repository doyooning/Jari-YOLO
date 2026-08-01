"""카메라별 분석 영상 / 탐지 JSON 파일 저장소.

data/uploads/{sourceId}/
    annotated.mp4      (Colab 이 만든 바운딩 박스 영상)
    detections.json    (프레임별 탐지 결과)
    meta.json          (원본 파일명 등)
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Optional

from app.core.config import UPLOAD_DIR

VIDEO_EXTENSIONS = (".mp4", ".webm", ".mov", ".m4v", ".avi")
MEDIA_TYPES = {
    ".mp4": "video/mp4",
    ".m4v": "video/mp4",
    ".webm": "video/webm",
    ".mov": "video/quicktime",
    ".avi": "video/x-msvideo",
}


@dataclass
class SourceAssets:
    sourceId: str
    videoPath: Optional[Path]
    detectionsPath: Optional[Path]
    videoFileName: Optional[str]

    @property
    def has_video(self) -> bool:
        return self.videoPath is not None and self.videoPath.exists()

    @property
    def has_detections(self) -> bool:
        return self.detectionsPath is not None and self.detectionsPath.exists()


def source_dir(source_id: str) -> Path:
    return UPLOAD_DIR / source_id


def get_assets(source_id: str) -> SourceAssets:
    directory = source_dir(source_id)
    video_path: Optional[Path] = None
    for ext in VIDEO_EXTENSIONS:
        candidate = directory / f"annotated{ext}"
        if candidate.exists():
            video_path = candidate
            break

    detections_path = directory / "detections.json"
    meta_path = directory / "meta.json"
    video_file_name = video_path.name if video_path else None
    if meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            video_file_name = meta.get("videoFileName") or video_file_name
        except (OSError, json.JSONDecodeError):
            pass

    return SourceAssets(
        sourceId=source_id,
        videoPath=video_path,
        detectionsPath=detections_path if detections_path.exists() else None,
        videoFileName=video_file_name,
    )


def media_type_for(path: Path) -> str:
    return MEDIA_TYPES.get(path.suffix.lower(), "application/octet-stream")


def save_video(source_id: str, upload: BinaryIO, original_name: str) -> Path:
    directory = source_dir(source_id)
    directory.mkdir(parents=True, exist_ok=True)

    ext = Path(original_name).suffix.lower()
    if ext not in VIDEO_EXTENSIONS:
        ext = ".mp4"

    # 확장자가 바뀌는 경우를 대비해 기존 영상은 정리한다.
    for old_ext in VIDEO_EXTENSIONS:
        old = directory / f"annotated{old_ext}"
        if old.exists():
            old.unlink()

    target = directory / f"annotated{ext}"
    with target.open("wb") as f:
        shutil.copyfileobj(upload, f)

    _write_meta(source_id, {"videoFileName": original_name})
    return target


def save_detections(source_id: str, payload: bytes) -> Path:
    directory = source_dir(source_id)
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / "detections.json"
    target.write_bytes(payload)
    return target


def _write_meta(source_id: str, updates: dict) -> None:
    meta_path = source_dir(source_id) / "meta.json"
    meta: dict = {}
    if meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            meta = {}
    meta.update(updates)
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
