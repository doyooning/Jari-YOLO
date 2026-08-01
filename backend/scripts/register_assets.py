"""Colab 결과물을 실행 중인 FastAPI 에 등록하는 헬퍼.

    python scripts/register_assets.py camera-a \
        --video /path/camera_a_result.mp4 \
        --detections /path/camera_a.detections.json

파일을 직접 복사해도 결과는 같다:
    backend/data/uploads/{sourceId}/annotated.mp4
    backend/data/uploads/{sourceId}/detections.json
"""

from __future__ import annotations

import argparse
import sys
import urllib.error
import urllib.request
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def _multipart_body(fields: list[tuple[str, Path, str]]) -> tuple[bytes, str]:
    boundary = f"----jari{uuid.uuid4().hex}"
    parts: list[bytes] = []
    for name, path, content_type in fields:
        parts.append(f"--{boundary}\r\n".encode())
        parts.append(
            f'Content-Disposition: form-data; name="{name}"; filename="{path.name}"\r\n'.encode()
        )
        parts.append(f"Content-Type: {content_type}\r\n\r\n".encode())
        parts.append(path.read_bytes())
        parts.append(b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), boundary


def main() -> None:
    parser = argparse.ArgumentParser(description="분석 영상 / 탐지 JSON 등록")
    parser.add_argument("source_id", help="예: camera-a")
    parser.add_argument("--video", type=Path, default=None)
    parser.add_argument("--detections", type=Path, default=None)
    parser.add_argument("--api", default="http://localhost:8000")
    args = parser.parse_args()

    if args.video is None and args.detections is None:
        raise SystemExit("--video 또는 --detections 중 하나는 필요합니다")

    fields: list[tuple[str, Path, str]] = []
    if args.video is not None:
        if not args.video.exists():
            raise SystemExit(f"파일 없음: {args.video}")
        fields.append(("annotatedVideo", args.video, "video/mp4"))
    if args.detections is not None:
        if not args.detections.exists():
            raise SystemExit(f"파일 없음: {args.detections}")
        fields.append(("detectionsJson", args.detections, "application/json"))

    body, boundary = _multipart_body(fields)
    url = f"{args.api.rstrip('/')}/api/sources/{args.source_id}/assets"
    request = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )

    try:
        with urllib.request.urlopen(request) as response:
            print(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        print(f"실패 ({exc.code}): {exc.read().decode('utf-8')}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
