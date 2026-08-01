"""FastAPI 진입점.

이 서버는 YOLO / PyTorch / CUDA 를 사용하지 않는다.
Colab 이 만들어 준 '바운딩 박스 영상 + 탐지 JSON' 을 받아
ROI 매핑 → 상태 판단 → 타임라인 제공만 담당한다.
"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.sources import router as sources_router
from app.core.config import ensure_data_dirs, load_settings, load_sources
from app.services.geometry import has_opencv

app = FastAPI(
    title="jari-yolo API",
    description="YOLO 분석 결과 기반 카페 테이블 상태 서비스",
    version="1.0.0",
)

# 발표용 데모라 오리진 제한 없이 열어 둔다.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(sources_router)


@app.on_event("startup")
def _startup() -> None:
    ensure_data_dirs()


@app.get("/api/health")
def health() -> dict:
    settings = load_settings()
    return {
        "status": "ok",
        "sourceCount": len(load_sources()),
        "opencv": has_opencv(),
        "voting": {"windowSize": settings.windowSize, "minVotes": settings.minVotes},
    }
