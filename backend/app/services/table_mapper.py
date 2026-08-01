"""탐지 객체 → 테이블 배정 (ROI 매핑).

- 테이블 위 물건(bag/laptop/book/cup/dish): 바운딩 박스 중심점이 objectZone 안이면 배정.
- 사람(person): seatZone 과의 겹침 비율이 가장 큰 테이블 하나에만 배정.
  겹침 비율이 임계값 미만이면 어떤 테이블에도 배정하지 않는다.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List

from app.core.config import SourceConfig, Settings
from app.models.schemas import Detection
from app.services.geometry import overlap_ratio_with_bbox, point_in_polygon


@dataclass
class TableAssignment:
    tableId: int
    classNames: List[str] = field(default_factory=list)
    personCount: int = 0

    @property
    def class_set(self) -> set[str]:
        return set(self.classNames)


def assign_detections(
    detections: List[Detection], source: SourceConfig, settings: Settings
) -> Dict[int, TableAssignment]:
    """한 시점의 탐지 결과를 테이블별로 배정한다."""
    result: Dict[int, TableAssignment] = {
        t.tableId: TableAssignment(tableId=t.tableId) for t in source.tables
    }

    person_class = settings.personClass

    for det in detections:
        if det.confidence < settings.minConfidence:
            continue

        if det.className == person_class:
            _assign_person(det, source, settings, result)
        else:
            _assign_object(det, source, settings, result)

    # 표시 순서를 안정적으로 유지
    for assignment in result.values():
        assignment.classNames = sorted(set(assignment.classNames))

    return result


def _assign_object(
    det: Detection,
    source: SourceConfig,
    settings: Settings,
    result: Dict[int, TableAssignment],
) -> None:
    """물건을 테이블에 배정한다. 바운딩 박스 중심점 기준.

    1순위는 objectZone(테이블 상판)이다. 어느 테이블의 objectZone 에도 안 들어가면
    seatZone(좌석 영역)에서 한 번 더 찾는다. 가방·노트북처럼 의자나 바닥에 두는
    물건이 통째로 무시되는 걸 막기 위해서다.
    seatZone 까지 볼 클래스는 settings.seatZoneObjectClasses 로 정한다.
    """
    cx, cy = det.bbox.center

    # 1순위: 테이블 상판
    for table in source.tables:
        if len(table.objectZone) < 3:
            continue
        if point_in_polygon((cx, cy), table.objectZone):
            result[table.tableId].classNames.append(det.className)
            return  # 물건 하나는 테이블 하나에만 배정

    # 2순위: 좌석 영역 (의자 위 가방, 바닥에 둔 노트북 등)
    if det.className not in settings.seatZoneObjectClasses:
        return

    for table in source.tables:
        if len(table.seatZone) < 3:
            continue
        if point_in_polygon((cx, cy), table.seatZone):
            result[table.tableId].classNames.append(det.className)
            return


def _assign_person(
    det: Detection,
    source: SourceConfig,
    settings: Settings,
    result: Dict[int, TableAssignment],
) -> None:
    rect = (det.bbox.x1, det.bbox.y1, det.bbox.x2, det.bbox.y2)

    best_table_id: int | None = None
    best_ratio = 0.0
    for table in source.tables:
        if len(table.seatZone) < 3:
            continue
        ratio = overlap_ratio_with_bbox(rect, table.seatZone)
        if ratio > best_ratio:
            best_ratio = ratio
            best_table_id = table.tableId

    if best_table_id is None or best_ratio < settings.personOverlapThreshold:
        return  # 통로에 서 있는 사람 등 → 어느 테이블에도 배정하지 않음

    assignment = result[best_table_id]
    assignment.classNames.append(settings.personClass)
    assignment.personCount += 1
