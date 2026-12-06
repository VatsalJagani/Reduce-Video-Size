import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reduce_video_size as rvs

needs_ffmpeg = pytest.mark.skipif(
    not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="needs ffmpeg"
)


def make_video(path: Path, width=640, height=360, seconds=2, rotate=None):
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"testsrc=size={width}x{height}:rate=25:duration={seconds}",
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency=440:duration={seconds}",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-shortest",
    ]
    if rotate is None:
        subprocess.run(cmd + [str(path)], check=True)
        return path
    # Phones record landscape frames and store a rotation flag; copy one in.
    plain = path.with_name("plain-" + path.name)
    subprocess.run(cmd + [str(plain)], check=True)
    subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-display_rotation:v:0",
            str(rotate),
            "-i",
            str(plain),
            "-c",
            "copy",
            str(path),
        ],
        check=True,
    )
    plain.unlink()
    return path


def dims(path: Path):
    out = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height",
            "-of",
            "csv=p=0",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    w, h = out.split(",")
    return int(w), int(h)


def test_output_path_for():
    assert rvs.output_path_for(Path("/a/clip.MP4")) == Path("/a/clip - updated.MP4")


def test_find_videos_filters(tmp_path):
    (tmp_path / "big.MP4").write_bytes(b"x" * 200)
    (tmp_path / "big.mov").write_bytes(b"x" * 200)
    (tmp_path / "small.mp4").write_bytes(b"x" * 10)
    (tmp_path / "notes.txt").write_bytes(b"x" * 200)
    (tmp_path / "big - updated.mp4").write_bytes(b"x" * 200)
    names = [p.name for p in rvs.find_videos(tmp_path, 100)]
    assert names == ["big.MP4", "big.mov"]


def test_build_command_is_an_argument_list():
    cmd = rvs.build_command(
        "ffmpeg", Path("a b; rm -rf ~.mp4"), Path("out.mp4"), 0.5, 23
    )
    assert cmd[cmd.index("-i") + 1] == "a b; rm -rf ~.mp4"


def test_scale_is_validated(tmp_path):
    with pytest.raises(SystemExit):
        rvs.main([str(tmp_path), "--scale", "1.5"])


def test_dry_run_changes_nothing(tmp_path, capsys):
    (tmp_path / "a.mp4").write_bytes(b"x" * 2048)
    assert rvs.main([str(tmp_path), "--min-size-mb", "0", "--dry-run"]) == 0
    assert "would process a.mp4" in capsys.readouterr().out
    assert sorted(p.name for p in tmp_path.iterdir()) == ["a.mp4"]


@needs_ffmpeg
def test_reduces_and_keeps_original(tmp_path):
    src = make_video(tmp_path / "clip.mp4")
    assert rvs.main([str(tmp_path), "--min-size-mb", "0", "--scale", "0.5"]) == 0
    out = tmp_path / "clip - updated.mp4"
    assert src.exists() and out.exists()
    assert dims(out) == (320, 180)


@needs_ffmpeg
def test_portrait_phone_video_stays_portrait(tmp_path):
    make_video(tmp_path / "phone.mp4", rotate=90)
    assert rvs.main([str(tmp_path), "--min-size-mb", "0", "--scale", "0.5"]) == 0
    w, h = dims(tmp_path / "phone - updated.mp4")
    assert h > w


@needs_ffmpeg
def test_delete_originals_only_after_success(tmp_path):
    make_video(tmp_path / "good.mp4")
    (tmp_path / "broken.mp4").write_bytes(b"not a video" * 200)
    code = rvs.main([str(tmp_path), "--min-size-mb", "0", "--delete-originals"])
    assert code == 1
    assert not (tmp_path / "good.mp4").exists()
    assert (tmp_path / "good - updated.mp4").exists()
    assert (tmp_path / "broken.mp4").exists()


@needs_ffmpeg
def test_rerun_does_not_shrink_outputs_again(tmp_path):
    make_video(tmp_path / "clip.mp4")
    rvs.main([str(tmp_path), "--min-size-mb", "0"])
    rvs.main([str(tmp_path), "--min-size-mb", "0"])
    assert not (tmp_path / "clip - updated - updated.mp4").exists()
