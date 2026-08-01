"""탐지 JSON → 시점별 테이블 상태 타임라인.

프론트는 <video> 의 currentTime 에 가장 가까운 '이전' 샘플을 골라 표시한다.
영상 간 시간 동기화는 하지 않는다(각 카메라 독립).
"""

from __future__ import annotations

from typing import List

from app.core.config import SourceConfig, Settings
from app.models.schemas import (
    STATUS_LABELS,
    DetectionDocument,
    TableStateOut,
    TimelineOut,
    TimelineSample,
)
from app.services.detection_loader import validate_against_source
from app.services.state_engine import SourceStateEngine, determine_status
from app.services.table_mapper import assign_detections


def _labels(class_names: List[str], settings: Settings) -> List[str]:
    return [settings.classLabels.get(name, name) for name in class_names]


def build_timeline(
    doc: DetectionDocument,
    source: SourceConfig,
    settings: Settings,
    video_file_name: str | None = None,
) -> TimelineOut:
    usable, warnings = validate_against_source(doc, source, settings)

    samples: List[TimelineSample] = []
    engine = SourceStateEngine([t.tableId for t in source.tables], settings)

    for frame in doc.frames:
        if usable:
            assignments = assign_detections(frame.detections, source, settings)
        else:
            assignments = {}

        table_states: List[TableStateOut] = []
        for table in source.tables:
            if not usable or not table.has_roi:
                if not usable:
                    reason = warnings[0] if warnings else "분석 데이터 오류"
                else:
                    reason = "ROI 미설정"
                table_states.append(
                    TableStateOut(
                        tableId=table.tableId,
                        name=table.name,
                        status="UNCERTAIN",
                        statusLabel=STATUS_LABELS["UNCERTAIN"],
                        rawStatus="UNCERTAIN",
                        objects=[],
                        objectLabels=[],
                        personCount=0,
                        reason=reason,
                    )
                )
                continue

            assignment = assignments[table.tableId]
            raw_status = determine_status(assignment.class_set, settings)
            final_status = engine.update(table.tableId, raw_status)

            table_states.append(
                TableStateOut(
                    tableId=table.tableId,
                    name=table.name,
                    status=final_status,  # type: ignore[arg-type]
                    statusLabel=STATUS_LABELS[final_status],
                    rawStatus=raw_status,  # type: ignore[arg-type]
                    objects=assignment.classNames,
                    objectLabels=_labels(assignment.classNames, settings),
                    personCount=assignment.personCount,
                )
            )

        samples.append(
            TimelineSample(
                timeSeconds=round(frame.timeSeconds, 3),
                frameIndex=frame.frameIndex,
                tables=table_states,
            )
        )

    duration = samples[-1].timeSeconds if samples else 0.0

    return TimelineOut(
        sourceId=source.sourceId,
        sourceName=source.sourceName,
        width=doc.width,
        height=doc.height,
        fps=doc.fps,
        durationSeconds=duration,
        videoFileName=video_file_name or doc.videoFileName,
        warnings=warnings,
        samples=samples,
    )


def uncertain_timeline(
    source: SourceConfig, reason: str, video_file_name: str | None = None
) -> TimelineOut:
    """탐지 JSON 자체가 없거나 읽히지 않을 때의 응답."""
    tables = [
        TableStateOut(
            tableId=t.tableId,
            name=t.name,
            status="UNCERTAIN",
            statusLabel=STATUS_LABELS["UNCERTAIN"],
            rawStatus="UNCERTAIN",
            objects=[],
            objectLabels=[],
            personCount=0,
            reason=reason,
        )
        for t in source.tables
    ]
    return TimelineOut(
        sourceId=source.sourceId,
        sourceName=source.sourceName,
        width=source.width,
        height=source.height,
        fps=30.0,
        durationSeconds=0.0,
        videoFileName=video_file_name,
        warnings=[reason],
        samples=[TimelineSample(timeSeconds=0.0, frameIndex=0, tables=tables)],
    )
