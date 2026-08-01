"""탐지 JSON 및 API 응답 스키마.

Colab YOLO 추론 단계에서 저장하는 탐지 JSON의 계약을 여기서 고정한다.
클래스 이름은 반드시 person / bag / laptop / book / cup / dish 를 사용한다.
(`plate` 는 사용하지 않는다.)
"""

from __future__ import annotations

from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator

TableStatus = Literal["AVAILABLE", "OCCUPIED", "BELONGINGS_ONLY", "UNCERTAIN"]

STATUS_LABELS: dict[str, str] = {
    "AVAILABLE": "이용 가능",
    "OCCUPIED": "이용 중",
    "BELONGINGS_ONLY": "소지품만 있음",
    "UNCERTAIN": "판단 불가",
}

#: YOLO 커스텀 모델이 탐지하는 클래스 목록.
SUPPORTED_CLASSES = ("person", "bag", "laptop", "book", "cup", "dish")


# --------------------------------------------------------------------------
# 탐지 JSON
# --------------------------------------------------------------------------
class BBox(BaseModel):
    x1: float
    y1: float
    x2: float
    y2: float

    @property
    def center(self) -> tuple[float, float]:
        return ((self.x1 + self.x2) / 2.0, (self.y1 + self.y2) / 2.0)

    @property
    def area(self) -> float:
        return max(0.0, self.x2 - self.x1) * max(0.0, self.y2 - self.y1)


class Detection(BaseModel):
    className: str
    confidence: float = 1.0
    bbox: BBox

    @field_validator("className")
    @classmethod
    def _normalize_class(cls, v: str) -> str:
        name = v.strip().lower()
        # 모델에 따라 plate 로 학습된 경우가 있어 dish 로 정규화한다.
        if name == "plate":
            return "dish"
        return name


class DetectionFrame(BaseModel):
    frameIndex: int = 0
    timeSeconds: float
    detections: List[Detection] = Field(default_factory=list)


class DetectionDocument(BaseModel):
    """Colab 이 저장하는 탐지 JSON 전체."""

    sourceId: str
    videoFileName: Optional[str] = None
    width: int
    height: int
    fps: float = 30.0
    frames: List[DetectionFrame] = Field(default_factory=list)


# --------------------------------------------------------------------------
# API 응답
# --------------------------------------------------------------------------
class TableConfigOut(BaseModel):
    tableId: int
    name: str
    hasRoi: bool


class SourceOut(BaseModel):
    sourceId: str
    sourceName: str
    width: int
    height: int
    tables: List[TableConfigOut]
    hasVideo: bool
    hasDetections: bool
    videoFileName: Optional[str] = None


class TableStateOut(BaseModel):
    tableId: int
    name: str
    status: TableStatus
    statusLabel: str
    rawStatus: TableStatus
    objects: List[str] = Field(default_factory=list)
    objectLabels: List[str] = Field(default_factory=list)
    personCount: int = 0
    reason: Optional[str] = None


class TimelineSample(BaseModel):
    timeSeconds: float
    frameIndex: int
    tables: List[TableStateOut]


class TimelineOut(BaseModel):
    sourceId: str
    sourceName: str
    width: int
    height: int
    fps: float
    durationSeconds: float
    videoFileName: Optional[str] = None
    warnings: List[str] = Field(default_factory=list)
    samples: List[TimelineSample]


class AssetUploadOut(BaseModel):
    sourceId: str
    annotatedVideo: Optional[str] = None
    detectionsJson: Optional[str] = None
    frameCount: int = 0
    warnings: List[str] = Field(default_factory=list)
