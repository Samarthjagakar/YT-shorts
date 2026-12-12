"""Cross-platform runtime executable discovery and subprocess helpers."""
from __future__ import annotations

import json
import os
import shutil
import struct
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

FPS = 60


def scene_frames(seconds: float) -> int:
    return round(seconds * FPS)


def chapter_timestamp(seconds: int) -> str:
    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes:02d}:{seconds:02d}"


def ffmetadata_text(text: str) -> str:
    return "".join("\\" + char if char in "\\=;#" else char for char in text)


def ffmpeg_path() -> str:
    configured = os.getenv("FFMPEG_BINARY")
    if configured and Path(configured).is_file():
        return str(Path(configured).resolve())
    found = shutil.which("ffmpeg")
    if found:
        return found
    root = Path(__file__).resolve().parents[1]
    name = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    for directory in ("bin", "win32"):
        local = root / directory / name
        if local.is_file():
            return str(local)
    try:
        import imageio_ffmpeg  # optional bootstrap used only when system FFmpeg is absent
        return imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError, RuntimeError):
        raise RuntimeError("FFmpeg was not found. Install FFmpeg or set FFMPEG_BINARY.") from None


def ffprobe_path() -> str:
    configured = os.getenv("FFPROBE_BINARY")
    if configured and Path(configured).is_file():
        return str(Path(configured).resolve())
    found = shutil.which("ffprobe")
    if found:
        return found
    ffmpeg = Path(ffmpeg_path())
    sibling = ffmpeg.with_name("ffprobe.exe" if os.name == "nt" else "ffprobe")
    if sibling.is_file():
        return str(sibling)
    raise RuntimeError("ffprobe was not found. Install a full FFmpeg distribution or set FFPROBE_BINARY.")


def probe_media(path: Path) -> dict:
    result = subprocess.run([ffprobe_path(), "-v", "error", "-show_streams", "-show_format", "-show_chapters",
                             "-of", "json", str(path)], check=True, capture_output=True, text=True)
    if result.stderr.strip():
        raise RuntimeError(f"ffprobe reported errors for {path.name}: {result.stderr.strip()}")
    return json.loads(result.stdout)


def mp4_box_order(path: Path) -> tuple[bytes, ...]:
    """Read the top-level MP4 layout without loading the video payload."""
    size = path.stat().st_size
    boxes = []
    with path.open("rb") as stream:
        while (offset := stream.tell()) < size:
            header = stream.read(8)
            if len(header) != 8:
                raise ValueError(f"Truncated MP4 box at byte {offset}: {path.name}")
            length, kind = struct.unpack(">I4s", header)
            minimum = 8
            if length == 1:
                extended = stream.read(8)
                if len(extended) != 8:
                    raise ValueError(f"Truncated MP4 extended size at byte {offset}: {path.name}")
                length = int.from_bytes(extended, "big")
                minimum = 16
            elif length == 0:
                length = size - offset
            if length < minimum or offset + length > size:
                raise ValueError(f"Invalid MP4 box {kind!r} at byte {offset}: {path.name}")
            boxes.append(kind)
            stream.seek(offset + length)
    return tuple(boxes)


def require_faststart(path: Path) -> None:
    boxes = mp4_box_order(path)
    if (not boxes or boxes[0] != b"ftyp" or b"moov" not in boxes or b"mdat" not in boxes
            or boxes.index(b"moov") > boxes.index(b"mdat")):
        raise ValueError(f"MP4 is missing a front-loaded movie index: {path.name}")


@contextmanager
def atomic_mp4(destination: Path) -> Iterator[Path]:
    """Publish a complete MP4 without moving it out of a private temporary directory."""
    staging = destination.with_name(f".export-{uuid4().hex}.tmp.mp4")
    try:
        yield staging
        require_faststart(staging)
        if os.name == "nt":
            # On Windows chmod controls the read-only attribute, not the NTFS DACL.
            # Reset only our new staged file to its parent folder's access policy.
            icacls = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "icacls.exe"
            result = subprocess.run([str(icacls), str(staging.resolve()), "/reset", "/Q"],
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            if result.returncode:
                raise OSError(f"Could not restore inherited MP4 permissions: {result.stdout.strip()}")
        os.chmod(staging, 0o644)
        staging.replace(destination)
        os.chmod(destination, 0o644)
    finally:
        staging.unlink(missing_ok=True)
