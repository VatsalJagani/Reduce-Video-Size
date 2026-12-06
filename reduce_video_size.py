"""Shrink videos by scaling them down and re-encoding them with H.264.

Works on one file or every video in a folder. Originals are kept unless you
pass --delete-originals, and even then a file is only deleted once its smaller
copy has been written and checked.

Usage:
    python reduce_video_size.py PATH [--scale 0.8] [--min-size-mb 10]
                                [--crf 23] [--delete-originals] [--dry-run]
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

VIDEO_EXTENSIONS = {".mp4", ".mov", ".m4v", ".mkv", ".avi", ".webm"}
OUTPUT_SUFFIX = " - updated"


def find_ffmpeg() -> str:
    """Return the ffmpeg binary: the system one, else the one from imageio-ffmpeg."""
    system = shutil.which("ffmpeg")
    if system:
        return system
    try:
        import imageio_ffmpeg  # optional dependency

        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        sys.exit(
            "ffmpeg not found. Install it (https://ffmpeg.org) or run: pip install imageio-ffmpeg"
        )


def output_path_for(video: Path) -> Path:
    """'clip.mp4' -> 'clip - updated.mp4' in the same folder."""
    return video.with_name(f"{video.stem}{OUTPUT_SUFFIX}{video.suffix}")


def find_videos(path: Path, min_size_bytes: int) -> list[Path]:
    """Videos at `path` bigger than `min_size_bytes`, skipping our own outputs."""
    if path.is_file():
        candidates = [path]
    else:
        candidates = sorted(p for p in path.iterdir() if p.is_file())
    return [
        p
        for p in candidates
        if p.suffix.lower() in VIDEO_EXTENSIONS
        and not p.stem.endswith(OUTPUT_SUFFIX)
        and p.stat().st_size > min_size_bytes
    ]


def build_command(
    ffmpeg: str, src: Path, dst: Path, scale: float, crf: int
) -> list[str]:
    """ffmpeg arguments. Phone rotation is applied automatically before scaling;
    sizes are rounded to even numbers, which H.264 needs."""
    scale_filter = f"scale=trunc(iw*{scale}/2)*2:trunc(ih*{scale}/2)*2"
    return [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(src),
        "-vf",
        scale_filter,
        "-c:v",
        "libx264",
        "-crf",
        str(crf),
        "-preset",
        "medium",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-map_metadata",
        "0",
        "-movflags",
        "+faststart",
        str(dst),
    ]


def probe_duration(ffmpeg: str, video: Path) -> float | None:
    """Duration in seconds using ffprobe when available, else None."""
    ffprobe = shutil.which("ffprobe") or str(Path(ffmpeg).with_name("ffprobe"))
    if not Path(ffprobe).exists() and not shutil.which(ffprobe):
        return None
    result = subprocess.run(
        [
            ffprobe,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "json",
            str(video),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    try:
        return float(json.loads(result.stdout)["format"]["duration"])
    except (KeyError, ValueError, json.JSONDecodeError):
        return None


def looks_complete(ffmpeg: str, src: Path, dst: Path) -> bool:
    """The new file exists, isn't empty, and (when we can tell) is as long as the original."""
    if not dst.is_file() or dst.stat().st_size == 0:
        return False
    a, b = probe_duration(ffmpeg, src), probe_duration(ffmpeg, dst)
    if a is None or b is None:
        return True
    return abs(a - b) <= max(1.0, a * 0.02)


def reduce_video(
    ffmpeg: str, src: Path, scale: float, crf: int, delete_original: bool
) -> Path:
    dst = output_path_for(src)
    subprocess.run(build_command(ffmpeg, src, dst, scale, crf), check=True)
    if not looks_complete(ffmpeg, src, dst):
        raise RuntimeError(f"{dst.name} looks incomplete; kept {src.name}")
    if delete_original:
        src.unlink()
    return dst


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("path", type=Path, help="a video file or a folder of videos")
    parser.add_argument(
        "--scale",
        type=float,
        default=0.8,
        help="size factor, 0 < scale <= 1 (default 0.8)",
    )
    parser.add_argument(
        "--min-size-mb",
        type=float,
        default=10,
        help="skip files smaller than this (default 10)",
    )
    parser.add_argument(
        "--crf",
        type=int,
        default=23,
        help="H.264 quality, lower is better (default 23)",
    )
    parser.add_argument(
        "--delete-originals",
        action="store_true",
        help="delete each original after a good copy is written",
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="list the files that would be processed"
    )
    args = parser.parse_args(argv)

    if not 0 < args.scale <= 1:
        parser.error("--scale must be greater than 0 and at most 1")
    if not args.path.exists():
        parser.error(f"{args.path} does not exist")

    videos = find_videos(args.path, int(args.min_size_mb * 1024 * 1024))
    if not videos:
        print("No videos to process.")
        return 0

    ffmpeg = None if args.dry_run else find_ffmpeg()
    failures = 0
    for video in videos:
        size_mb = video.stat().st_size / 1024 / 1024
        if args.dry_run:
            print(f"would process {video.name} ({size_mb:.1f} MB)")
            continue
        try:
            dst = reduce_video(
                ffmpeg, video, args.scale, args.crf, args.delete_originals
            )
            new_mb = dst.stat().st_size / 1024 / 1024
            print(f"{video.name}: {size_mb:.1f} MB -> {new_mb:.1f} MB")
        except (subprocess.CalledProcessError, RuntimeError) as exc:
            failures += 1
            print(f"{video.name}: failed ({exc})", file=sys.stderr)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
