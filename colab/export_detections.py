"""Colab: 기존 YOLOv5 분석 결과 → 탐지 JSON 변환기.

기존 영상 분석 코드는 그대로 두고, 탐지 좌표만 추가로 뽑아내기 위한 스크립트다.
YOLO 추론을 여기서 새로 구현하지 않는다.

------------------------------------------------------------------
사용법 A (권장) — detect.py 에 --save-txt --save-conf 만 추가
------------------------------------------------------------------
현재 노트북(yolov5 test)의 추론 설정은 --img 640 --conf 0.4 다.
여기에 --save-txt --save-conf --name 만 추가하면 된다.
바운딩 박스 결과 영상은 지금까지와 똑같이 생성된다.

    %cd /content/yolov5/
    !python detect.py --weights runs/train/yolov5s_results/weights/best.pt \
        --img 640 --conf 0.4 \
        --source ../test/camera_a.mp4 \
        --save-txt --save-conf --name camera_a

--img 값은 이 변환기와 무관하다. detect.py 가 바운딩 박스를 원본 프레임 크기로
되돌려 저장하고 --save-txt 라벨도 원본 기준 정규화 좌표(0~1)이므로,
아래 변환은 --video 에서 읽은 원본 해상도만 곱하면 된다.

--conf 0.4 는 기존 설정 그대로 유지한다. 백엔드 settings.json 의 minConfidence 도
0.4 로 맞춰 두었으므로, 기준을 더 엄격하게 하고 싶을 때만 그 값을 올리면 된다
(0.4 아래로 내리는 것은 여기서 이미 걸러졌기 때문에 효과가 없다).
--name 을 주면 결과가 exp, exp2 … 대신 runs/detect/camera_a 로 고정된다.

그 다음 이 스크립트로 labels/*.txt 를 JSON 으로 변환한다.

    !python /content/export_detections.py \
        --labels-dir runs/detect/camera_a/labels \
        --source-id camera-a \
        --video runs/detect/camera_a/camera_a.mp4 \
        --out /content/camera_a.detections.json

카메라 B는 --source ../test/camera_b.mp4, --name camera_b,
--source-id camera-b 로 같은 과정을 반복한다.

------------------------------------------------------------------
결과 영상 코덱 변환 (브라우저 재생을 위해 필요)
------------------------------------------------------------------
detect.py 는 mp4 컨테이너로 저장하지만 코덱이 mp4v(MPEG-4 Part 2)라
Chrome 에서 재생되지 않는다. H.264 로 한 번 변환한다.

    !ffmpeg -y -i runs/detect/camera_a/camera_a.mp4 \
        -vcodec libx264 -pix_fmt yuv420p -movflags +faststart \
        /content/camera_a_result.mp4

------------------------------------------------------------------
사용법 B — torch.hub 로 직접 추론하며 저장 (영상 결과가 이미 있을 때는 불필요)
------------------------------------------------------------------
    from export_detections import DetectionRecorder

    recorder = DetectionRecorder("camera-a", width=1920, height=1080, fps=30,
                                 video_file_name="camera_a_result.mp4")
    for frame_index, frame in enumerate(frames):
        if not recorder.should_sample(frame_index):
            continue                      # 약 0.5초마다만 저장
        results = model(frame)            # 기존 추론 코드 그대로
        for *xyxy, conf, cls in results.xyxy[0].tolist():
            recorder.add(frame_index, CLASS_NAMES[int(cls)], conf, xyxy)
    recorder.save("/content/camera_a.detections.json")

------------------------------------------------------------------
클래스 이름은 반드시 아래 6종을 쓴다. plate 는 dish 로 정규화된다.
    person, bag, laptop, book, cup, dish
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Dict, List, Sequence

#: 커스텀 모델의 클래스 인덱스 → 이름.
#: 노트북의 `%cat data.yaml` 출력(nc: 6)과 일치함을 확인했다.
#:     names: ['person', 'bag', 'laptop', 'book', 'cup', 'dish']
#: 데이터셋을 다시 학습해 순서가 바뀌면 여기도 같이 바꿔야 한다.
CLASS_NAMES: List[str] = ["person", "bag", "laptop", "book", "cup", "dish"]

#: 모델이 plate 로 학습된 경우를 대비한 정규화 표.
CLASS_ALIASES: Dict[str, str] = {"plate": "dish", "plates": "dish", "cups": "cup"}

SAMPLE_INTERVAL_SECONDS = 0.5


def normalize_class(name: str) -> str:
    key = name.strip().lower()
    return CLASS_ALIASES.get(key, key)


class DetectionRecorder:
    """프레임별 탐지 결과를 모아 서비스용 JSON 스키마로 저장한다."""

    def __init__(
        self,
        source_id: str,
        width: int,
        height: int,
        fps: float,
        video_file_name: str | None = None,
        sample_interval: float = SAMPLE_INTERVAL_SECONDS,
    ) -> None:
        self.source_id = source_id
        self.width = int(width)
        self.height = int(height)
        self.fps = float(fps) or 30.0
        self.video_file_name = video_file_name
        self.frame_step = max(1, int(round(self.fps * sample_interval)))
        self._frames: Dict[int, list] = {}

    def should_sample(self, frame_index: int) -> bool:
        return frame_index % self.frame_step == 0

    def add(
        self,
        frame_index: int,
        class_name: str,
        confidence: float,
        xyxy: Sequence[float],
    ) -> None:
        """픽셀 좌표(x1, y1, x2, y2) 기준으로 탐지 하나를 기록한다."""
        name = normalize_class(class_name)
        x1, y1, x2, y2 = (float(v) for v in xyxy)
        self._frames.setdefault(frame_index, []).append(
            {
                "className": name,
                "confidence": round(float(confidence), 4),
                "bbox": {
                    "x1": round(x1, 1),
                    "y1": round(y1, 1),
                    "x2": round(x2, 1),
                    "y2": round(y2, 1),
                },
            }
        )

    def mark_empty_frame(self, frame_index: int) -> None:
        """탐지가 하나도 없는 프레임도 명시적으로 남긴다(→ AVAILABLE 판단 근거)."""
        self._frames.setdefault(frame_index, [])

    def to_dict(self) -> dict:
        frames = []
        for frame_index in sorted(self._frames):
            frames.append(
                {
                    "frameIndex": frame_index,
                    "timeSeconds": round(frame_index / self.fps, 3),
                    "detections": self._frames[frame_index],
                }
            )
        return {
            "sourceId": self.source_id,
            "videoFileName": self.video_file_name,
            "width": self.width,
            "height": self.height,
            "fps": self.fps,
            "frames": frames,
        }

    def save(self, path: str | Path) -> Path:
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"저장 완료: {out}  (프레임 {len(self._frames)}개)")
        return out


# --------------------------------------------------------------------------
# detect.py --save-txt 결과(labels/*.txt) → JSON
# --------------------------------------------------------------------------
_LABEL_PATTERN = re.compile(r"_(\d+)$")


def _frame_index_from_name(stem: str) -> int:
    """detect.py 는 `{영상이름}_{프레임번호}.txt` 로 저장한다(1부터 시작)."""
    match = _LABEL_PATTERN.search(stem)
    if not match:
        return 0
    return max(0, int(match.group(1)) - 1)


def _probe_video(video_path: Path) -> tuple[int, int, float, int]:
    """cv2 로 영상 해상도/fps/총 프레임 수를 읽는다. 실패하면 기본값."""
    try:
        import cv2  # Colab 에는 기본 설치되어 있다

        cap = cv2.VideoCapture(str(video_path))
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or 1920
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or 1080
        fps = float(cap.get(cv2.CAP_PROP_FPS)) or 30.0
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 0
        cap.release()
        return width, height, fps, total
    except Exception as exc:  # pragma: no cover
        print(f"영상 정보를 읽지 못해 기본값을 사용합니다 ({exc})")
        return 1920, 1080, 30.0, 0


def convert_labels_dir(
    labels_dir: Path,
    source_id: str,
    video_path: Path | None,
    out_path: Path,
    sample_interval: float = SAMPLE_INTERVAL_SECONDS,
) -> Path:
    if video_path is not None and video_path.exists():
        width, height, fps, total_frames = _probe_video(video_path)
        video_file_name = video_path.name
    else:
        width, height, fps, total_frames = 1920, 1080, 30.0, 0
        video_file_name = None
        print("영상 경로를 못 찾아 1920x1080 / 30fps 로 가정합니다. 실제 값과 다르면 --video 로 결과 영상을 지정하세요.")

    recorder = DetectionRecorder(
        source_id, width, height, fps, video_file_name, sample_interval
    )

    label_files = sorted(labels_dir.glob("*.txt"))
    if not label_files:
        raise SystemExit(f"라벨 파일이 없습니다: {labels_dir}")

    # detect.py 는 탐지가 하나도 없는 프레임에 대해서는 라벨 파일을 만들지 않는다.
    # 그대로 두면 '아무도 없는 구간'이 타임라인에서 통째로 빠져서
    # 프론트가 직전 상태(이용 중)를 계속 보여 주고 AVAILABLE 로 넘어가지 못한다.
    # 그래서 영상 전체 길이에 걸쳐 샘플 시점을 먼저 빈 프레임으로 깔아 둔다.
    if total_frames <= 0:
        total_frames = max(
            (_frame_index_from_name(f.stem) for f in label_files), default=0
        ) + 1
        print(f"총 프레임 수를 라벨에서 추정합니다: {total_frames}")

    for frame_index in range(0, total_frames, recorder.frame_step):
        recorder.mark_empty_frame(frame_index)

    for label_file in label_files:
        frame_index = _frame_index_from_name(label_file.stem)
        if not recorder.should_sample(frame_index):
            continue

        recorder.mark_empty_frame(frame_index)
        for line in label_file.read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) < 5:
                continue
            cls_idx = int(float(parts[0]))
            cx, cy, w, h = (float(v) for v in parts[1:5])
            conf = float(parts[5]) if len(parts) >= 6 else 1.0

            # YOLO 정규화 xywh → 픽셀 xyxy
            x1 = (cx - w / 2) * width
            y1 = (cy - h / 2) * height
            x2 = (cx + w / 2) * width
            y2 = (cy + h / 2) * height

            if cls_idx >= len(CLASS_NAMES):
                print(f"알 수 없는 클래스 인덱스 {cls_idx} 무시")
                continue

            recorder.add(frame_index, CLASS_NAMES[cls_idx], conf, (x1, y1, x2, y2))

    return recorder.save(out_path)


def main() -> None:
    parser = argparse.ArgumentParser(description="YOLOv5 라벨 → 탐지 JSON 변환")
    parser.add_argument("--labels-dir", required=True, type=Path)
    parser.add_argument("--source-id", required=True, help="예: camera-a")
    parser.add_argument("--video", type=Path, default=None, help="결과 영상 경로 (해상도/fps 추출용)")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--interval", type=float, default=SAMPLE_INTERVAL_SECONDS)
    args = parser.parse_args()

    convert_labels_dir(
        args.labels_dir, args.source_id, args.video, args.out, args.interval
    )


if __name__ == "__main__":
    main()
