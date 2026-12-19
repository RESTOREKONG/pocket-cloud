"""Video probing and live ffmpeg fragmented-MP4 streaming helpers."""

from __future__ import annotations

import asyncio
import functools
import json
import re
import shutil
import subprocess
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path

from app.security import PathSecurityError

MAX_START_SECONDS = 86_400.0
VALID_STREAM_QUALITIES = ("original", "compat", "720p", "480p")

COPY_COMPAT_VIDEO_CODECS = frozenset({"h264", "hevc", "vp9", "av1"})
COPY_COMPAT_AUDIO_CODECS = frozenset({"aac", "mp3"})


@dataclass(frozen=True)
class VideoInfo:
    duration: float | None
    width: int | None
    height: int | None
    video_codec: str | None
    audio_codec: str | None
    has_audio: bool
    size_bytes: int


def _find_tool(name: str) -> str | None:
    base_dir = Path(__file__).resolve().parent.parent
    local_tool = base_dir / "bin" / name
    if local_tool.is_file():
        return str(local_tool)
    return shutil.which(name)


def ffmpeg_bin() -> str | None:
    return _find_tool("ffmpeg")


def ffprobe_bin() -> str | None:
    return _find_tool("ffprobe")


def has_ffmpeg() -> bool:
    return ffmpeg_bin() is not None


@functools.lru_cache(maxsize=4)
def _query_video_decoders(binary: str) -> frozenset[str]:
    codecs: set[str] = set()
    try:
        res = subprocess.run([binary, "-hide_banner", "-decoders"], capture_output=True, text=True, timeout=5.0, check=False)
        if res.returncode != 0:
            return frozenset()
        for line in res.stdout.splitlines():
            stripped = line.strip()
            if not stripped.startswith("V"):
                continue
            parts = stripped.split(None, 2)
            if len(parts) >= 2:
                codecs.add(parts[1].lower())
            m = re.search(r"\(codec\s+([a-z0-9_]+)\)", stripped, flags=re.IGNORECASE)
            if m:
                codecs.add(m.group(1).lower())
    except Exception:
        return frozenset()
    return frozenset(codecs)


def can_decode_video(video_codec: str | None) -> bool:
    binary = ffmpeg_bin()
    if not binary or not video_codec:
        return False
    return video_codec.strip().lower() in _query_video_decoders(binary)


def _ensure_safe_regular_file(target: Path) -> str:
    if target.is_symlink() or not target.is_file():
        raise PathSecurityError("Target is not a regular file")
    abs_str = str(target.resolve())
    if not target.is_absolute():
        raise PathSecurityError("Invalid non-absolute file path")
    return abs_str


def probe_video(target: Path) -> VideoInfo:
    abs_path = _ensure_safe_regular_file(target)
    size_bytes = target.stat().st_size
    probe = ffprobe_bin()
    if not probe:
        return VideoInfo(None, None, None, None, None, False, size_bytes)

    cmd = [probe, "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", abs_path]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=5.0, check=False)
        if res.returncode != 0 or not res.stdout:
            raise ValueError("ffprobe failed")
        data = json.loads(res.stdout)
    except Exception:
        return VideoInfo(None, None, None, None, None, False, size_bytes)

    duration: float | None = None
    fmt = data.get("format") or {}
    if fmt.get("duration") is not None:
        try:
            dur_val = float(fmt["duration"])
            if dur_val >= 0:
                duration = dur_val
        except (TypeError, ValueError):
            pass

    width: int | None = None
    height: int | None = None
    video_codec: str | None = None
    audio_codec: str | None = None
    has_audio = False

    for stream in data.get("streams") or []:
        ctype = stream.get("codec_type")
        if ctype == "video" and video_codec is None:
            raw_vc = stream.get("codec_name")
            video_codec = str(raw_vc).lower() if raw_vc else None
            try:
                w = int(stream.get("width") or 0)
                h = int(stream.get("height") or 0)
                if w > 0 and h > 0:
                    width, height = w, h
            except (TypeError, ValueError):
                pass
        elif ctype == "audio" and not has_audio:
            has_audio = True
            raw_ac = stream.get("codec_name")
            audio_codec = str(raw_ac).lower() if raw_ac else None

    return VideoInfo(duration, width, height, video_codec, audio_codec, has_audio, size_bytes)


def _h264_encode_args(
    *, max_height: int, video_bitrate: str, maxrate: str, bufsize: str, audio_bitrate: str | None = None
) -> list[str]:
    args = [
        "-vf", f"scale=-2:trunc(min(ih\\,{max_height})/2)*2",
        "-pix_fmt", "yuv420p",
        "-c:v", "libopenh264",
        "-b:v", video_bitrate,
        "-maxrate", maxrate,
        "-bufsize", bufsize,
    ]
    if audio_bitrate is not None:
        args.extend(["-c:a", "aac", "-b:a", audio_bitrate, "-ac", "2"])
    return args


def build_ffmpeg_args(
    target: Path, quality: str, start_sec: float = 0.0, info: VideoInfo | None = None
) -> list[str]:
    binary = ffmpeg_bin()
    if not binary:
        raise RuntimeError("ffmpeg is not installed")
    if quality not in ("compat", "720p", "480p"):
        raise ValueError(f"Unsupported transcode quality: {quality}")
    if start_sec < 0 or start_sec > MAX_START_SECONDS:
        raise ValueError("Invalid start offset")

    abs_path = _ensure_safe_regular_file(target)
    cmd: list[str] = [binary, "-nostdin", "-hide_banner", "-loglevel", "error"]
    if start_sec > 0:
        cmd.extend(["-ss", f"{start_sec:.3f}"])
    cmd.extend(["-i", abs_path, "-map", "0:v:0", "-map", "0:a:0?"])

    if quality == "compat":
        vcodec = info.video_codec if info else None
        acodec = info.audio_codec if info else None
        if vcodec in COPY_COMPAT_VIDEO_CODECS:
            cmd.extend(["-c:v", "copy"])
        else:
            cmd.extend(_h264_encode_args(max_height=1080, video_bitrate="2400k", maxrate="3200k", bufsize="6400k"))
        if acodec in COPY_COMPAT_AUDIO_CODECS:
            cmd.extend(["-c:a", "copy"])
        else:
            cmd.extend(["-c:a", "aac", "-b:a", "128k", "-ac", "2"])
    elif quality == "720p":
        cmd.extend(_h264_encode_args(max_height=720, video_bitrate="1800k", maxrate="2500k", bufsize="5000k", audio_bitrate="128k"))
    else:
        cmd.extend(_h264_encode_args(max_height=480, video_bitrate="900k", maxrate="1300k", bufsize="2600k", audio_bitrate="96k"))

    cmd.extend(["-f", "mp4", "-movflags", "frag_keyframe+empty_moov+default_base_moof", "pipe:1"])
    return cmd


class TranscodeLimiter:
    def __init__(self, max_concurrent: int = 2) -> None:
        self._max = max(1, max_concurrent)
        self._active = 0

    async def try_acquire(self) -> bool:
        if self._active >= self._max:
            return False
        self._active += 1
        return True

    def release_nowait(self) -> None:
        if self._active > 0:
            self._active -= 1

    async def release(self) -> None:
        self.release_nowait()


def _kill_if_running(proc: asyncio.subprocess.Process) -> None:
    if proc.returncode is None:
        try:
            proc.kill()
        except ProcessLookupError:
            pass


async def terminate_process(proc: asyncio.subprocess.Process) -> None:
    if proc.returncode is not None:
        return
    try:
        proc.terminate()
    except ProcessLookupError:
        return
    try:
        await asyncio.wait_for(proc.wait(), timeout=2.0)
    except asyncio.TimeoutError:
        try:
            proc.kill()
        except ProcessLookupError:
            pass
        try:
            await asyncio.wait_for(proc.wait(), timeout=2.0)
        except asyncio.TimeoutError:
            pass


async def start_ffmpeg_stream(
    cmd: list[str], limiter: TranscodeLimiter
) -> tuple[bytes, asyncio.subprocess.Process, AsyncIterator[bytes]]:
    proc = await asyncio.create_subprocess_exec(
        *cmd, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    assert proc.stdout is not None and proc.stderr is not None

    try:
        first_chunk = await asyncio.wait_for(proc.stdout.read(64 * 1024), timeout=15.0)
        if not first_chunk:
            err_bytes = await asyncio.wait_for(proc.stderr.read(4096), timeout=2.0)
            raise RuntimeError(err_bytes.decode("utf-8", errors="ignore").strip() or "No video output produced")
    except BaseException:
        limiter.release_nowait()
        await terminate_process(proc)
        raise

    async def _drain_stderr() -> None:
        try:
            while await proc.stderr.read(4096):
                pass
        except Exception:
            pass

    stderr_task = asyncio.create_task(_drain_stderr())

    async def _chunks() -> AsyncIterator[bytes]:
        try:
            yield first_chunk
            while True:
                chunk = await proc.stdout.read(64 * 1024)
                if not chunk:
                    break
                yield chunk
        finally:
            limiter.release_nowait()
            stderr_task.cancel()
            if proc.returncode is None:
                try:
                    proc.terminate()
                except ProcessLookupError:
                    pass
                asyncio.get_running_loop().call_later(5.0, _kill_if_running, proc)
            try:
                await stderr_task
            except asyncio.CancelledError:
                pass
            await terminate_process(proc)

    return first_chunk, proc, _chunks()
