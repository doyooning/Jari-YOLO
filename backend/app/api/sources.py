"""카메라 소스 API.

GET  /api/sources
POST /api/sources/{sourceId}/assets
GET  /api/sources/{sourceId}/video
GET  /api/sources/{sourceId}/timeline
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse

from app.core.config import get_source, load_settings, load_sources
from app.models.schemas import AssetUploadOut, SourceOut, TableConfigOut, TimelineOut
from app.services import asset_store
from app.services.detection_loader import DetectionLoadError, load_document
from app.services.timeline_builder import build_timeline, uncertain_timeline

router = APIRouter(prefix="/api/sources", tags=["sources"])

CHUNK_SIZE = 1024 * 1024


def _require_source(source_id: str):
    source = get_source(source_id)
    if source is None:
        raise HTTPException(status_code=404, detail=f"알 수 없는 카메라: {source_id}")
    return source


@router.get("", response_model=list[SourceOut])
def list_sources() -> list[SourceOut]:
    result: list[SourceOut] = []
    for source in load_sources():
        assets = asset_store.get_assets(source.sourceId)
        result.append(
            SourceOut(
                sourceId=source.sourceId,
                sourceName=source.sourceName,
                width=source.width,
                height=source.height,
                tables=[
                    TableConfigOut(tableId=t.tableId, name=t.name, hasRoi=t.has_roi)
                    for t in source.tables
                ],
                hasVideo=assets.has_video,
                hasDetections=assets.has_detections,
                videoFileName=assets.videoFileName,
            )
        )
    return result


@router.post("/{source_id}/assets", response_model=AssetUploadOut)
async def upload_assets(
    source_id: str,
    annotatedVideo: Optional[UploadFile] = File(default=None),
    detectionsJson: Optional[UploadFile] = File(default=None),
) -> AssetUploadOut:
    """Colab 결과물(바운딩 박스 영상 / 탐지 JSON)을 등록한다."""
    source = _require_source(source_id)

    if annotatedVideo is None and detectionsJson is None:
        raise HTTPException(
            status_code=400, detail="annotatedVideo 또는 detectionsJson 중 하나는 필요합니다"
        )

    warnings: list[str] = []
    video_name: Optional[str] = None
    detections_name: Optional[str] = None
    frame_count = 0

    if annotatedVideo is not None:
        saved = asset_store.save_video(
            source_id, annotatedVideo.file, annotatedVideo.filename or "annotated.mp4"
        )
        video_name = saved.name

    if detectionsJson is not None:
        payload = await detectionsJson.read()
        try:
            json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise HTTPException(status_code=400, detail=f"JSON 파싱 실패: {exc}") from exc

        saved = asset_store.save_detections(source_id, payload)
        detections_name = saved.name

        # 저장 후 스키마 검증 (실패해도 파일은 남기고 경고만 준다)
        try:
            doc = load_document(saved)
            frame_count = len(doc.frames)
            settings = load_settings()
            from app.services.detection_loader import validate_against_source

            _, validation_warnings = validate_against_source(doc, source, settings)
            warnings.extend(validation_warnings)
        except DetectionLoadError as exc:
            warnings.append(str(exc))

    return AssetUploadOut(
        sourceId=source_id,
        annotatedVideo=video_name,
        detectionsJson=detections_name,
        frameCount=frame_count,
        warnings=warnings,
    )


@router.get("/{source_id}/video")
def get_video(source_id: str, request: Request):
    """분석 영상 스트리밍. <video> 의 탐색(seek)을 위해 Range 요청을 지원한다."""
    _require_source(source_id)
    assets = asset_store.get_assets(source_id)
    if not assets.has_video or assets.videoPath is None:
        raise HTTPException(status_code=404, detail="등록된 분석 영상이 없습니다")

    path: Path = assets.videoPath
    file_size = path.stat().st_size
    media_type = asset_store.media_type_for(path)
    range_header = request.headers.get("range")

    if not range_header:
        return FileResponse(
            path,
            media_type=media_type,
            headers={"Accept-Ranges": "bytes", "Cache-Control": "no-store"},
        )

    try:
        raw_range = range_header.replace("bytes=", "", 1)
        start_str, _, end_str = raw_range.partition("-")
        start = int(start_str) if start_str else 0
        end = int(end_str) if end_str else file_size - 1
    except ValueError:
        raise HTTPException(status_code=416, detail="잘못된 Range 헤더")

    start = max(0, start)
    end = min(end, file_size - 1)
    if start > end:
        return Response(
            status_code=416, headers={"Content-Range": f"bytes */{file_size}"}
        )

    def iter_file():
        with path.open("rb") as f:
            f.seek(start)
            remaining = end - start + 1
            while remaining > 0:
                chunk = f.read(min(CHUNK_SIZE, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)
                yield chunk

    return StreamingResponse(
        iter_file(),
        status_code=206,
        media_type=media_type,
        headers={
            "Content-Range": f"bytes {start}-{end}/{file_size}",
            "Accept-Ranges": "bytes",
            "Content-Length": str(end - start + 1),
            "Cache-Control": "no-store",
        },
    )


@router.get("/{source_id}/timeline", response_model=TimelineOut)
def get_timeline(source_id: str) -> TimelineOut:
    """시점별 테이블 상태 타임라인."""
    source = _require_source(source_id)
    settings = load_settings()
    assets = asset_store.get_assets(source_id)

    if not assets.has_detections or assets.detectionsPath is None:
        return uncertain_timeline(
            source, "탐지 JSON 이 등록되지 않았습니다", assets.videoFileName
        )

    try:
        doc = load_document(assets.detectionsPath)
    except DetectionLoadError as exc:
        return uncertain_timeline(source, str(exc), assets.videoFileName)

    return build_timeline(doc, source, settings, assets.videoFileName)
