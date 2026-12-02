"""
Video Conversion Engine for DocuTools.
Supports multi-format video transcoding (WebM, MP4, MKV, AVI, MOV, GIF, MP3, WAV)
using a bundled FFmpeg binary (imageio-ffmpeg) or system FFmpeg.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Callable, Dict, List, Optional

from docutools.core.validator import validate_file

# Codec and container presets keyed by normalized uppercase format name.
_FORMAT_PRESETS: Dict[str, List[str]] = {
    "WEBM": [
        "-c:v", "libvpx-vp9", "-crf", "30", "-b:v", "0", "-row-mt", "1",
        "-c:a", "libopus", "-b:a", "128k",
    ],
    "MP4": [
        "-c:v", "libx264", "-preset", "medium", "-crf", "23", "-pix_fmt", "yuv420p",
        "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
    ],
    "MKV": [
        "-c:v", "libx264", "-preset", "medium", "-crf", "23", "-pix_fmt", "yuv420p",
        "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
        "-c:a", "aac", "-b:a", "192k",
    ],
    "MOV": [
        "-c:v", "libx264", "-preset", "medium", "-crf", "23", "-pix_fmt", "yuv420p",
        "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
        "-c:a", "aac", "-b:a", "192k",
    ],
    "AVI": [
        "-c:v", "mpeg4", "-q:v", "5",
        "-c:a", "libmp3lame", "-b:a", "192k",
    ],
    "GIF": [
        "-vf", "fps=12,scale=640:-1:flags=lanczos", "-loop", "0",
    ],
    "MP3": [
        "-vn", "-c:a", "libmp3lame", "-q:a", "2",
    ],
    "WAV": [
        "-vn", "-c:a", "pcm_s16le",
    ],
}


class VideoEngine:
    """Headless FFmpeg-backed video format converter."""

    SUPPORTED_OUTPUT_FORMATS: List[str] = list(_FORMAT_PRESETS.keys())

    @staticmethod
    def get_ffmpeg_executable() -> str:
        """Locate an FFmpeg executable (system PATH first, then bundled imageio-ffmpeg)."""
        system_ffmpeg = shutil.which("ffmpeg")
        if system_ffmpeg:
            return system_ffmpeg

        try:
            import imageio_ffmpeg

            exe = imageio_ffmpeg.get_ffmpeg_exe()
            if exe and Path(exe).is_file():
                return exe
        except Exception:
            pass

        raise RuntimeError(
            "FFmpeg executable not found. Please install imageio-ffmpeg or ensure ffmpeg is on PATH."
        )

    @staticmethod
    def convert_video(
        input_video_path: str | Path,
        output_format: str,
        output_dir: Optional[str | Path] = None,
        progress_callback: Optional[Callable[[int, str], None]] = None,
    ) -> str:
        """
        Convert a video file (e.g. MP4, WebM, MKV, AVI, MOV) to another video, GIF, or audio format.
        """
        src_p = Path(input_video_path)
        valid, msg = validate_file(src_p, expected_type="video")
        if not valid:
            raise ValueError(msg)

        fmt = output_format.strip().upper()
        if fmt not in _FORMAT_PRESETS:
            supported = ", ".join(_FORMAT_PRESETS.keys())
            raise ValueError(f"Unsupported target video format '{output_format}'. Supported: {supported}")

        out_d = Path(output_dir) if output_dir else src_p.parent
        out_d.mkdir(parents=True, exist_ok=True)

        dest_ext = fmt.lower()
        out_p = out_d / f"{src_p.stem}.{dest_ext}"
        if out_p.resolve() == src_p.resolve():
            out_p = out_d / f"{src_p.stem}_converted.{dest_ext}"

        ffmpeg_exe = VideoEngine.get_ffmpeg_executable()

        if progress_callback:
            progress_callback(10, f"Transcoding {src_p.name} to {fmt}...")

        cmd = [
            ffmpeg_exe,
            "-y",
            "-hide_banner",
            "-loglevel", "error",
            "-i", str(src_p),
            *_FORMAT_PRESETS[fmt],
            str(out_p),
        ]

        run_kwargs: Dict[str, object] = {
            "capture_output": True,
            "text": True,
            "check": False,
        }
        if os.name == "nt":
            run_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

        result = subprocess.run(cmd, **run_kwargs)
        if result.returncode != 0:
            err_tail = (result.stderr or result.stdout or "Unknown FFmpeg error").strip()
            if fmt in ("MP3", "WAV") and "does not contain any stream" in err_tail.lower():
                raise RuntimeError(f"Cannot extract {fmt}: '{src_p.name}' has no audio track.")
            raise RuntimeError(f"Video conversion to {fmt} failed: {err_tail}")

        if not out_p.is_file() or out_p.stat().st_size == 0:
            raise RuntimeError(f"Video conversion produced an empty or missing file: {out_p}")

        if progress_callback:
            progress_callback(100, f"Converted {src_p.name} to {out_p.name}")

        return str(out_p)
