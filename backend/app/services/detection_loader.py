"""탐지 JSON 로딩 및 검증."""

from __future__ import annotations

import json
from pathlib import Path
from typing import List, Tuple

from pydantic import ValidationError

from app.core.config import SourceConfig, Settings
from app.models.schemas import SUPPORTED_CLASSES, DetectionDocument


class DetectionLoadError(Exception):
    """탐지 JSON 을 읽을 수 없을 때. 호출부에서 UNCERTAIN 으로 처리한다."""


def load_document(path: Path) -> DetectionDocument:
    if not path.exists():
        raise DetectionLoadError(f"탐지 JSON 파일이 없습니다: {path.name}")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise DetectionLoadError(f"탐지 JSON 을 읽을 수 없습니다: {exc}") from exc

    try:
        doc = DetectionDocument.model_validate(raw)
    except ValidationError as exc:
        raise DetectionLoadError(f"탐지 JSON 스키마 오류: {exc.error_count()}건") from exc

    if not doc.frames:
        raise DetectionLoadError("탐지 결과 프레임이 비어 있습니다")

    # 시간 순 정렬 보장 (프론트의 '가장 가까운 이전 결과' 탐색 전제)
    doc.frames.sort(key=lambda f: f.timeSeconds)
    return doc


def validate_against_source(
    doc: DetectionDocument, source: SourceConfig, settings: Settings
) -> Tuple[bool, List[str]]:
    """탐지 JSON 이 해당 카메라 설정과 맞는지 확인한다.

    Returns:
        (usable, warnings). usable=False 면 모든 테이블을 UNCERTAIN 으로 둔다.
    """
    warnings: List[str] = []
    usable = True

    if doc.sourceId != source.sourceId:
        warnings.append(
            f"탐지 JSON 의 sourceId({doc.sourceId})가 설정({source.sourceId})과 다릅니다"
        )

    tol = settings.resolutionTolerance
    w_diff = abs(doc.width - source.width) / max(1, source.width)
    h_diff = abs(doc.height - source.height) / max(1, source.height)
    if w_diff > tol or h_diff > tol:
        warnings.append(
            f"해상도 불일치: 탐지 JSON {doc.width}x{doc.height} / ROI 설정 "
            f"{source.width}x{source.height} → UNCERTAIN 처리"
        )
        usable = False

    if not any(t.has_roi for t in source.tables):
        warnings.append("이 카메라에 설정된 ROI 가 없습니다 → UNCERTAIN 처리")
        usable = False

    unknown = {
        d.className
        for f in doc.frames
        for d in f.detections
        if d.className not in SUPPORTED_CLASSES
    }
    if unknown:
        warnings.append(f"지원하지 않는 클래스 무시: {', '.join(sorted(unknown))}")

    return usable, warnings
