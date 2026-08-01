"""테이블 상태 판단 + 순간 탐지 오류 보정(투표).

상태 우선순위
  1) person / cup / dish 중 하나라도 있으면 OCCUPIED
  2) bag / laptop / book 중 하나라도 있으면 BELONGINGS_ONLY
  3) 아무 것도 없으면 AVAILABLE
  데이터·설정 오류는 UNCERTAIN.

규칙을 바꾸려면 backend/config/settings.json 의
occupiedClasses / belongingsClasses / voting 항목을 수정한다.
"""

from __future__ import annotations

from collections import deque
from typing import Deque, Dict, Iterable

from app.core.config import Settings


def determine_status(class_names: Iterable[str], settings: Settings) -> str:
    """한 시점의 배정 결과만으로 상태를 판단한다(보정 전, raw 상태)."""
    names = set(class_names)

    if names & set(settings.occupiedClasses):
        return "OCCUPIED"

    if names & set(settings.belongingsClasses):
        return "BELONGINGS_ONLY"

    return "AVAILABLE"


class StatusVoter:
    """테이블 하나의 최근 N개 raw 상태를 보고 최종 상태를 정한다.

    같은 상태가 임계 횟수 이상 나와야 최종 상태를 바꾼다.
    AVAILABLE 은 임계값을 더 높게 둬서 보수적으로 전환한다.
    """

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._window: Deque[str] = deque(maxlen=max(1, settings.windowSize))
        self._current: str = settings.initialStatus

    @property
    def current(self) -> str:
        return self._current

    def push(self, raw_status: str) -> str:
        self._window.append(raw_status)

        if raw_status == self._current:
            return self._current

        required = self._settings.minVotes.get(raw_status, self._settings.windowSize)

        # 워밍업: 아직 창이 다 차지 않은 영상 도입부에서는 임계값을 창 크기까지만 요구한다.
        # (그렇지 않으면 첫 몇 초가 항상 UNCERTAIN 으로 보인다.)
        required = min(required, len(self._window))

        votes = sum(1 for s in self._window if s == raw_status)
        if votes >= required:
            self._current = raw_status

        return self._current


class SourceStateEngine:
    """카메라 한 대의 모든 테이블에 대한 투표기를 묶어서 관리한다."""

    def __init__(self, table_ids: Iterable[int], settings: Settings) -> None:
        self._voters: Dict[int, StatusVoter] = {
            table_id: StatusVoter(settings) for table_id in table_ids
        }

    def update(self, table_id: int, raw_status: str) -> str:
        voter = self._voters[table_id]
        return voter.push(raw_status)
