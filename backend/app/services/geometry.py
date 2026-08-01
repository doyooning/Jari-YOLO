"""다각형 ROI 판정에 필요한 기하 연산.

OpenCV 가 설치되어 있으면 `cv2.pointPolygonTest` 를 사용하고,
없으면 동일한 판정을 하는 순수 파이썬 구현으로 대체한다.
(FastAPI 서버는 YOLO/PyTorch/CUDA 를 쓰지 않으므로 무거운 의존성을 강제하지 않는다.)
"""

from __future__ import annotations

from typing import List, Sequence, Tuple

Point = Tuple[float, float]
Polygon = Sequence[Point]

try:  # pragma: no cover - 환경에 따라 갈림
    import cv2  # type: ignore
    import numpy as np  # type: ignore

    _HAS_CV2 = True
except Exception:  # pragma: no cover
    cv2 = None  # type: ignore
    np = None  # type: ignore
    _HAS_CV2 = False


def has_opencv() -> bool:
    return _HAS_CV2


def _point_in_polygon_py(point: Point, polygon: Polygon) -> bool:
    """Ray casting. 경계 위의 점도 내부로 취급한다."""
    x, y = point
    n = len(polygon)
    inside = False
    for i in range(n):
        x1, y1 = polygon[i]
        x2, y2 = polygon[(i + 1) % n]
        # 경계 위 판정
        cross = (x2 - x1) * (y - y1) - (y2 - y1) * (x - x1)
        if abs(cross) < 1e-9 and min(x1, x2) - 1e-9 <= x <= max(x1, x2) + 1e-9 \
                and min(y1, y2) - 1e-9 <= y <= max(y1, y2) + 1e-9:
            return True
        if (y1 > y) != (y2 > y):
            x_cross = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if x < x_cross:
                inside = not inside
    return inside


def point_in_polygon(point: Point, polygon: Polygon) -> bool:
    """점이 다각형 내부(경계 포함)에 있는지 판정한다."""
    if len(polygon) < 3:
        return False
    if _HAS_CV2:
        contour = np.array(polygon, dtype=np.float32).reshape(-1, 1, 2)
        return cv2.pointPolygonTest(contour, (float(point[0]), float(point[1])), False) >= 0
    return _point_in_polygon_py(point, polygon)


def polygon_area(polygon: Polygon) -> float:
    """신발끈 공식."""
    n = len(polygon)
    if n < 3:
        return 0.0
    total = 0.0
    for i in range(n):
        x1, y1 = polygon[i]
        x2, y2 = polygon[(i + 1) % n]
        total += x1 * y2 - x2 * y1
    return abs(total) / 2.0


def _clip_polygon_by_edge(
    polygon: List[Point], a: Point, b: Point
) -> List[Point]:
    """Sutherland–Hodgman: 볼록 클리퍼의 한 변(a→b) 안쪽만 남긴다."""

    def inside(p: Point) -> bool:
        return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]) >= 0

    def intersect(p: Point, q: Point) -> Point:
        x1, y1 = p
        x2, y2 = q
        x3, y3 = a
        x4, y4 = b
        denom = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
        if abs(denom) < 1e-12:
            return q
        t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / denom
        return (x1 + t * (x2 - x1), y1 + t * (y2 - y1))

    if not polygon:
        return []

    output: List[Point] = []
    prev = polygon[-1]
    prev_inside = inside(prev)
    for curr in polygon:
        curr_inside = inside(curr)
        if curr_inside:
            if not prev_inside:
                output.append(intersect(prev, curr))
            output.append(curr)
        elif prev_inside:
            output.append(intersect(prev, curr))
        prev, prev_inside = curr, curr_inside
    return output


def _ensure_ccw(polygon: Polygon) -> List[Point]:
    """부호 있는 면적이 음수면 뒤집어 반시계 방향으로 맞춘다."""
    total = 0.0
    n = len(polygon)
    for i in range(n):
        x1, y1 = polygon[i]
        x2, y2 = polygon[(i + 1) % n]
        total += x1 * y2 - x2 * y1
    pts = list(polygon)
    return pts if total >= 0 else pts[::-1]


def rect_polygon_intersection_area(
    rect: Tuple[float, float, float, float], polygon: Polygon
) -> float:
    """축 정렬 사각형과 다각형의 교집합 면적.

    사각형(볼록)을 클리퍼로 사용하므로 다각형이 오목해도 정확하다.
    """
    if len(polygon) < 3:
        return 0.0
    x1, y1, x2, y2 = rect
    if x2 <= x1 or y2 <= y1:
        return 0.0

    clip = [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]  # 화면 좌표계 기준 CCW
    subject = _ensure_ccw(polygon)
    for i in range(len(clip)):
        subject = _clip_polygon_by_edge(subject, clip[i], clip[(i + 1) % len(clip)])
        if not subject:
            return 0.0
    return polygon_area(subject)


def overlap_ratio_with_bbox(
    rect: Tuple[float, float, float, float], polygon: Polygon
) -> float:
    """(교집합 면적 / 바운딩 박스 면적). 사람 배정 점수로 사용한다."""
    x1, y1, x2, y2 = rect
    box_area = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    if box_area <= 0:
        return 0.0
    return rect_polygon_intersection_area(rect, polygon) / box_area
