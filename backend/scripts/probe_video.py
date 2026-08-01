"""외부 도구 없이 MP4 메타데이터를 읽는다 (해상도 / fps / 길이).

ffmpeg 나 opencv 를 설치하지 않고도 sources.json 의 width/height 를 맞추기 위한 도구다.
MP4 박스 구조만 파싱하므로 표준 mp4(H.264/HEVC 등)면 동작한다.

    python scripts/probe_video.py "D:/영상/camera_a.mp4" [...]
"""

from __future__ import annotations

import struct
import sys
from pathlib import Path
from typing import BinaryIO, Iterator


def _iter_boxes(f: BinaryIO, end: int) -> Iterator[tuple[bytes, int, int]]:
    """(박스 타입, 내용 시작 위치, 내용 끝 위치) 를 차례로 내놓는다."""
    while f.tell() + 8 <= end:
        start = f.tell()
        header = f.read(8)
        if len(header) < 8:
            return
        size, box_type = struct.unpack(">I4s", header)
        content_start = start + 8

        if size == 1:  # 64비트 확장 크기
            size = struct.unpack(">Q", f.read(8))[0]
            content_start = start + 16
        elif size == 0:  # 파일 끝까지
            size = end - start

        box_end = start + size
        if size < 8 or box_end > end:
            return

        yield box_type, content_start, box_end
        f.seek(box_end)


def _find(f: BinaryIO, end: int, path: list[bytes]) -> tuple[int, int] | None:
    """중첩 박스 경로를 따라가 (내용 시작, 끝) 을 찾는다."""
    target, rest = path[0], path[1:]
    for box_type, content_start, box_end in _iter_boxes(f, end):
        if box_type != target:
            continue
        if not rest:
            return content_start, box_end
        f.seek(content_start)
        found = _find(f, box_end, rest)
        if found:
            return found
    return None


def _fixed_16_16(raw: bytes) -> float:
    return struct.unpack(">I", raw)[0] / 65536.0


def probe(path: Path) -> dict:
    size = path.stat().st_size
    with path.open("rb") as f:
        moov = _find(f, size, [b"moov"])
        if moov is None:
            raise ValueError("moov 박스를 찾을 수 없습니다 (표준 mp4가 아닐 수 있음)")
        moov_start, moov_end = moov

        # 영상 트랙 찾기: tkhd 의 width/height 가 0 이 아닌 트랙
        width = height = 0
        duration_seconds = 0.0
        frame_count = 0

        f.seek(moov_start)
        for box_type, trak_start, trak_end in _iter_boxes(f, moov_end):
            if box_type != b"trak":
                continue

            f.seek(trak_start)
            tkhd = _find(f, trak_end, [b"tkhd"])
            if tkhd is None:
                continue
            tkhd_start, _ = tkhd
            f.seek(tkhd_start)
            version = f.read(1)[0]
            f.seek(tkhd_start + (96 if version == 1 else 84) - 8)
            w = _fixed_16_16(f.read(4))
            h = _fixed_16_16(f.read(4))
            if w <= 0 or h <= 0:
                continue  # 오디오 등 비영상 트랙

            width, height = int(round(w)), int(round(h))

            # mdhd: 이 트랙의 timescale / duration
            f.seek(trak_start)
            mdhd = _find(f, trak_end, [b"mdia", b"mdhd"])
            if mdhd is not None:
                mdhd_start, _ = mdhd
                f.seek(mdhd_start)
                mver = f.read(1)[0]
                f.seek(mdhd_start + 4)
                if mver == 1:
                    _, _, timescale, dur = struct.unpack(">QQIQ", f.read(28))
                else:
                    _, _, timescale, dur = struct.unpack(">IIII", f.read(16))
                if timescale:
                    duration_seconds = dur / timescale

            # stts: 프레임 수 합계
            f.seek(trak_start)
            stts = _find(f, trak_end, [b"mdia", b"minf", b"stbl", b"stts"])
            if stts is not None:
                stts_start, _ = stts
                f.seek(stts_start + 4)  # version + flags
                entry_count = struct.unpack(">I", f.read(4))[0]
                for _ in range(entry_count):
                    sample_count, _delta = struct.unpack(">II", f.read(8))
                    frame_count += sample_count
            break

    fps = (frame_count / duration_seconds) if duration_seconds > 0 else 0.0
    return {
        "file": path.name,
        "sizeMB": round(size / (1024 * 1024), 1),
        "width": width,
        "height": height,
        "durationSeconds": round(duration_seconds, 2),
        "frameCount": frame_count,
        "fps": round(fps, 2),
    }


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit("사용법: python scripts/probe_video.py <영상경로> [...]")

    for arg in sys.argv[1:]:
        path = Path(arg)
        if not path.exists():
            print(f"{arg}: 파일 없음")
            continue
        try:
            info = probe(path)
        except Exception as exc:
            print(f"{path.name}: 읽기 실패 ({exc})")
            continue
        print(
            f"{info['file']}\n"
            f"  해상도 : {info['width']} x {info['height']}\n"
            f"  길이   : {info['durationSeconds']}초 ({info['frameCount']} 프레임)\n"
            f"  fps    : {info['fps']}\n"
            f"  용량   : {info['sizeMB']} MB"
        )


if __name__ == "__main__":
    main()
