"""설정 파일(sources.json / settings.json) 로더."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, List

BACKEND_DIR = Path(__file__).resolve().parents[2]
CONFIG_DIR = BACKEND_DIR / "config"
DATA_DIR = BACKEND_DIR / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
PROCESSED_DIR = DATA_DIR / "processed"

SOURCES_PATH = CONFIG_DIR / "sources.json"
SETTINGS_PATH = CONFIG_DIR / "settings.json"

Polygon = List[tuple[float, float]]


@dataclass
class TableConfig:
    tableId: int
    name: str
    objectZone: Polygon = field(default_factory=list)
    seatZone: Polygon = field(default_factory=list)

    @property
    def has_roi(self) -> bool:
        return len(self.objectZone) >= 3 or len(self.seatZone) >= 3


@dataclass
class SourceConfig:
    sourceId: str
    sourceName: str
    width: int
    height: int
    tables: List[TableConfig] = field(default_factory=list)


@dataclass
class Settings:
    minConfidence: float = 0.35
    personClass: str = "person"
    personOverlapThreshold: float = 0.15
    occupiedClasses: tuple[str, ...] = ("person", "cup", "dish")
    belongingsClasses: tuple[str, ...] = ("bag", "laptop", "book")
    #: objectZone 에서 못 찾은 경우 seatZone 에서 한 번 더 찾아볼 물건 클래스.
    seatZoneObjectClasses: tuple[str, ...] = ("bag", "laptop", "book", "cup", "dish")
    windowSize: int = 5
    minVotes: dict[str, int] = field(
        default_factory=lambda: {
            "OCCUPIED": 3,
            "BELONGINGS_ONLY": 3,
            "AVAILABLE": 4,
            "UNCERTAIN": 3,
        }
    )
    initialStatus: str = "UNCERTAIN"
    resolutionTolerance: float = 0.02
    classLabels: dict[str, str] = field(default_factory=dict)


def _as_polygon(raw: Any) -> Polygon:
    if not isinstance(raw, list):
        return []
    points: Polygon = []
    for item in raw:
        if isinstance(item, (list, tuple)) and len(item) >= 2:
            points.append((float(item[0]), float(item[1])))
    return points


def load_sources() -> List[SourceConfig]:
    """sources.json 을 읽어 카메라별 ROI 설정을 반환한다."""
    raw = json.loads(SOURCES_PATH.read_text(encoding="utf-8"))
    sources: List[SourceConfig] = []
    for item in raw.get("sources", []):
        tables = [
            TableConfig(
                tableId=int(t["tableId"]),
                name=str(t.get("name") or f"{t['tableId']}번 테이블"),
                objectZone=_as_polygon(t.get("objectZone")),
                seatZone=_as_polygon(t.get("seatZone")),
            )
            for t in item.get("tables", [])
        ]
        sources.append(
            SourceConfig(
                sourceId=str(item["sourceId"]),
                sourceName=str(item.get("sourceName") or item["sourceId"]),
                width=int(item.get("width", 1920)),
                height=int(item.get("height", 1080)),
                tables=tables,
            )
        )
    return sources


def get_source(source_id: str) -> SourceConfig | None:
    for source in load_sources():
        if source.sourceId == source_id:
            return source
    return None


def load_settings() -> Settings:
    """settings.json 을 읽는다. 파일이 없거나 항목이 빠지면 기본값을 쓴다."""
    defaults = Settings()
    if not SETTINGS_PATH.exists():
        return defaults

    raw = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    voting = raw.get("voting", {}) or {}
    min_votes = dict(defaults.minVotes)
    min_votes.update({k: int(v) for k, v in (voting.get("minVotes") or {}).items()})

    return Settings(
        minConfidence=float(raw.get("minConfidence", defaults.minConfidence)),
        personClass=str(raw.get("personClass", defaults.personClass)),
        personOverlapThreshold=float(
            raw.get("personOverlapThreshold", defaults.personOverlapThreshold)
        ),
        occupiedClasses=tuple(raw.get("occupiedClasses") or defaults.occupiedClasses),
        belongingsClasses=tuple(
            raw.get("belongingsClasses") or defaults.belongingsClasses
        ),
        # 빈 배열([])은 '기능 끔'이라는 의미이므로 or 기본값으로 되살리면 안 된다.
        seatZoneObjectClasses=tuple(
            raw["seatZoneObjectClasses"]
            if "seatZoneObjectClasses" in raw
            else defaults.seatZoneObjectClasses
        ),
        windowSize=int(voting.get("windowSize", defaults.windowSize)),
        minVotes=min_votes,
        initialStatus=str(voting.get("initialStatus", defaults.initialStatus)),
        resolutionTolerance=float(
            raw.get("resolutionTolerance", defaults.resolutionTolerance)
        ),
        classLabels=dict(raw.get("classLabels") or {}),
    )


def ensure_data_dirs() -> None:
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
