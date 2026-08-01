"""핵심 로직 자체 점검 스크립트 (추가 의존성 없이 실행).

    python scripts/selftest.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import Settings, SourceConfig, TableConfig, load_settings  # noqa: E402
from app.models.schemas import BBox, Detection  # noqa: E402
from app.services.geometry import (  # noqa: E402
    overlap_ratio_with_bbox,
    point_in_polygon,
    polygon_area,
    rect_polygon_intersection_area,
)
from app.services.state_engine import StatusVoter, determine_status  # noqa: E402
from app.services.table_mapper import assign_detections  # noqa: E402

SQUARE = [(0.0, 0.0), (100.0, 0.0), (100.0, 100.0), (0.0, 100.0)]
CONCAVE = [(0, 0), (100, 0), (100, 100), (50, 40), (0, 100)]  # ㄷ 자 모양


def check(label: str, condition: bool) -> None:
    print(f"{'PASS' if condition else 'FAIL'}  {label}")
    if not condition:
        raise AssertionError(label)


def test_geometry() -> None:
    check("정사각형 내부 점", point_in_polygon((50, 50), SQUARE))
    check("정사각형 외부 점", not point_in_polygon((150, 50), SQUARE))
    check("경계 위 점은 내부", point_in_polygon((0, 50), SQUARE))
    check("오목 다각형 파인 부분은 외부", not point_in_polygon((50, 95), CONCAVE))
    check("오목 다각형 왼쪽 뿔 안쪽은 내부", point_in_polygon((2, 95), CONCAVE))
    check("오목 다각형 오른쪽 뿔 안쪽은 내부", point_in_polygon((98, 95), CONCAVE))

    check("면적 계산", abs(polygon_area(SQUARE) - 10000) < 1e-6)
    check(
        "완전 포함 교집합",
        abs(rect_polygon_intersection_area((10, 10, 60, 60), SQUARE) - 2500) < 1e-6,
    )
    check(
        "절반 겹침 비율 0.5",
        abs(overlap_ratio_with_bbox((50, 0, 150, 100), SQUARE) - 0.5) < 1e-6,
    )
    check("겹침 없음", overlap_ratio_with_bbox((200, 200, 300, 300), SQUARE) == 0.0)


def test_status_rules() -> None:
    s = load_settings()
    check("person → OCCUPIED", determine_status({"person"}, s) == "OCCUPIED")
    check("cup 단독 → OCCUPIED", determine_status({"cup"}, s) == "OCCUPIED")
    check("dish 단독 → OCCUPIED", determine_status({"dish"}, s) == "OCCUPIED")
    check("cup+dish → OCCUPIED", determine_status({"cup", "dish"}, s) == "OCCUPIED")
    check(
        "bag+laptop → BELONGINGS_ONLY",
        determine_status({"bag", "laptop"}, s) == "BELONGINGS_ONLY",
    )
    check("book → BELONGINGS_ONLY", determine_status({"book"}, s) == "BELONGINGS_ONLY")
    check("빈 집합 → AVAILABLE", determine_status(set(), s) == "AVAILABLE")
    check(
        "laptop+cup → OCCUPIED (컵 우선)",
        determine_status({"laptop", "cup"}, s) == "OCCUPIED",
    )


def test_voting() -> None:
    s = load_settings()

    voter = StatusVoter(s)
    for _ in range(3):
        voter.push("OCCUPIED")
    check("OCCUPIED 3회 → 전환", voter.current == "OCCUPIED")

    # OCCUPIED 상태에서 AVAILABLE 이 3회만 나오면 아직 안 바뀐다 (임계 4회)
    voter.push("AVAILABLE")
    voter.push("AVAILABLE")
    voter.push("AVAILABLE")
    check("AVAILABLE 3회는 유지", voter.current == "OCCUPIED")
    voter.push("AVAILABLE")
    check("AVAILABLE 4회 → 전환", voter.current == "AVAILABLE")

    # 프롬프트 예시: O O A O A → OCCUPIED
    voter2 = StatusVoter(s)
    for status in ["OCCUPIED", "OCCUPIED", "AVAILABLE", "OCCUPIED", "AVAILABLE"]:
        voter2.push(status)
    check("O,O,A,O,A → OCCUPIED", voter2.current == "OCCUPIED")

    # 워밍업: 영상 도입부에서는 첫 결과를 바로 채택한다 (계속 UNCERTAIN 방지)
    warm = StatusVoter(s)
    warm.push("OCCUPIED")
    check("첫 샘플은 즉시 채택", warm.current == "OCCUPIED")

    # 워밍업이 끝난 뒤에는(창이 다 찬 뒤) 정상 임계값이 적용된다
    warm2 = StatusVoter(s)
    for _ in range(5):
        warm2.push("OCCUPIED")
    warm2.push("BELONGINGS_ONLY")
    warm2.push("BELONGINGS_ONLY")
    check("창이 찬 뒤 2회로는 전환 안 됨", warm2.current == "OCCUPIED")
    warm2.push("BELONGINGS_ONLY")
    check("창이 찬 뒤 3회면 전환", warm2.current == "BELONGINGS_ONLY")

    # 순간 누락 1회로는 상태가 바뀌지 않는다
    voter3 = StatusVoter(s)
    for _ in range(4):
        voter3.push("OCCUPIED")
    voter3.push("AVAILABLE")
    check("단발 누락 무시", voter3.current == "OCCUPIED")


def test_mapper() -> None:
    s = load_settings()
    source = SourceConfig(
        sourceId="test",
        sourceName="테스트",
        width=1000,
        height=1000,
        tables=[
            TableConfig(
                tableId=1,
                name="1번",
                objectZone=[(0, 0), (200, 0), (200, 200), (0, 200)],
                seatZone=[(0, 0), (300, 0), (300, 300), (0, 300)],
            ),
            TableConfig(
                tableId=2,
                name="2번",
                objectZone=[(600, 0), (800, 0), (800, 200), (600, 200)],
                seatZone=[(500, 0), (900, 0), (900, 300), (500, 300)],
            ),
        ],
    )

    dets = [
        Detection(className="cup", confidence=0.9, bbox=BBox(x1=90, y1=90, x2=110, y2=110)),
        Detection(className="bag", confidence=0.9, bbox=BBox(x1=690, y1=90, x2=710, y2=110)),
        # 2번 테이블 seatZone 에 더 많이 겹치는 사람
        Detection(className="person", confidence=0.9, bbox=BBox(x1=450, y1=50, x2=750, y2=350)),
        # 통로에 서 있는 사람 (어느 seatZone 과도 거의 안 겹침)
        Detection(className="person", confidence=0.9, bbox=BBox(x1=950, y1=600, x2=1000, y2=900)),
        # confidence 미달 → 무시
        Detection(className="dish", confidence=0.10, bbox=BBox(x1=95, y1=95, x2=105, y2=105)),
    ]

    result = assign_detections(dets, source, s)
    check("1번 테이블 = cup", result[1].classNames == ["cup"])
    check("2번 테이블 = bag, person", result[2].classNames == ["bag", "person"])
    check("사람 중복 배정 없음", result[1].personCount + result[2].personCount == 1)
    check("낮은 confidence 제외", "dish" not in result[1].classNames)

    check("1번 상태 OCCUPIED", determine_status(result[1].class_set, s) == "OCCUPIED")
    check("2번 상태 OCCUPIED", determine_status(result[2].class_set, s) == "OCCUPIED")


def _two_table_source() -> SourceConfig:
    return SourceConfig(
        sourceId="test",
        sourceName="테스트",
        width=1000,
        height=1000,
        tables=[
            TableConfig(
                tableId=1,
                name="1번",
                objectZone=[(100, 100), (300, 100), (300, 300), (100, 300)],
                seatZone=[(0, 0), (400, 0), (400, 400), (0, 400)],
            ),
            TableConfig(
                tableId=2,
                name="2번",
                objectZone=[(700, 100), (900, 100), (900, 300), (700, 300)],
                seatZone=[(600, 0), (1000, 0), (1000, 400), (600, 400)],
            ),
        ],
    )


def test_seatzone_object_fallback() -> None:
    """objectZone 밖 + seatZone 안에 있는 물건도 테이블에 배정되는지."""
    s = load_settings()
    source = _two_table_source()

    def box(cx, cy, r=10):
        return BBox(x1=cx - r, y1=cy - r, x2=cx + r, y2=cy + r)

    # (350,350): 1번 objectZone 밖, seatZone 안 → 의자 위 가방 상황
    chair_bag = Detection(className="bag", confidence=0.9, bbox=box(350, 350))
    # (200,200): 1번 objectZone 안 → 테이블 위
    table_cup = Detection(className="cup", confidence=0.9, bbox=box(200, 200))
    # (500,500): 어느 zone 에도 없음 (통로)
    aisle_bag = Detection(className="bag", confidence=0.9, bbox=box(500, 500))

    result = assign_detections([chair_bag, table_cup, aisle_bag], source, s)
    check("의자 위 가방이 seatZone 으로 배정됨", "bag" in result[1].classNames)
    check("테이블 위 컵도 그대로 배정됨", "cup" in result[1].classNames)
    check("통로의 가방은 배정 안 됨", result[2].classNames == [])
    check(
        "가방만 있으면 BELONGINGS_ONLY",
        determine_status({"bag"}, s) == "BELONGINGS_ONLY",
    )

    # objectZone 이 seatZone 보다 우선한다: 2번 objectZone(800,200)은
    # 1번 seatZone 밖이므로 2번에만 들어가야 한다
    result2 = assign_detections(
        [Detection(className="laptop", confidence=0.9, bbox=box(800, 200))], source, s
    )
    check("objectZone 매칭이 우선", result2[2].classNames == ["laptop"])
    check("다른 테이블에 중복 배정 없음", result2[1].classNames == [])

    # 기능 끄기: seatZoneObjectClasses = [] 이면 예전 동작
    off = load_settings()
    off.seatZoneObjectClasses = ()
    result3 = assign_detections([chair_bag], source, off)
    check("빈 목록이면 seatZone 폴백 꺼짐", result3[1].classNames == [])


def test_plate_normalization() -> None:
    det = Detection(className="Plate", confidence=0.9, bbox=BBox(x1=0, y1=0, x2=10, y2=10))
    check("plate → dish 로 정규화", det.className == "dish")


def main() -> None:
    test_geometry()
    test_status_rules()
    test_voting()
    test_mapper()
    test_seatzone_object_fallback()
    test_plate_normalization()
    print("\n전체 통과")


if __name__ == "__main__":
    main()
