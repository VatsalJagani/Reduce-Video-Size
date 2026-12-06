# Reduce Video Size

Shrink phone videos by scaling them down and re-encoding them with H.264. Point it at one video or a whole folder.

```bash
python reduce_video_size.py "~/Videos/Trip"            # every video over 10 MB, 80% size
python reduce_video_size.py clip.mp4 --scale 0.5       # one file, half size
python reduce_video_size.py "~/Videos/Trip" --dry-run  # see what it would do
```

Each video is saved next to the original as `name - updated.mp4`. Originals are kept unless you add `--delete-originals`, and even then a file is only deleted after its new copy is written and checked.

| Option | Default | What it does |
|---|---|---|
| `--scale` | `0.8` | New size as a fraction of the old one |
| `--min-size-mb` | `10` | Skip smaller files |
| `--crf` | `23` | Quality: lower is better and bigger |
| `--delete-originals` | off | Remove each original after a good copy |
| `--dry-run` | off | Only list the files |

## Setup

Needs Python 3.10+ and [ffmpeg](https://ffmpeg.org/download.html). No ffmpeg on your system? `pip install imageio-ffmpeg` brings its own.

Portrait phone videos stay portrait, and audio and the recording date are kept.

## Tests

```bash
pip install pytest
pytest
```
