#!/usr/bin/env python3
"""Assemble the model shot at the edit's integral frame duration on macOS."""

import argparse
import json
import os
import sys
from pathlib import Path
from subprocess import Popen, check_output, run

os.chdir(Path(__file__).resolve().parent)
sys.path.insert(0, str(Path.cwd().parent))
from master import F, drum_timing

p = argparse.ArgumentParser()
p.add_argument("--out", type=Path, default=Path("shot.mp4"))
p.add_argument("--samples", type=int, default=3)
p.add_argument("--scale", type=float, default=1.45)
p.add_argument("--preset", default="fast")
p.add_argument("--preview", action="store_true")
args = p.parse_args()
fps = F
d = drum_timing()
print(json.dumps(d, ensure_ascii=False, indent=2), flush=True)
duration = d["frames"] / fps
times = [
    0,
    d["membrane"],
    d["quill"],
    d["start"] + min(0.71, 0.4 * (d["voice"] - d["start"])),
    0.29 * d["start"] + 0.71 * d["voice"],
    d["voice"] + min(1.22, 0.7 * (d["moving"] - d["voice"])),
    d["moving"],
    d["line"],
    d["stop"],
    duration,
]
assert all(j > i for i, j in zip(times, times[1:])), times
w, h = (960, 540) if args.preview else (1920, 1080)
run(["bash", "build.sh"], check=True)
cmd = [
    "./studio",
    w,
    h,
    0,
    d["frames"],
    duration,
    d["start"],
    d["voice"],
    d["stop"],
    args.scale,
    args.samples,
    d["membrane"],
    d["quill"],
    d["moving"],
    d["line"],
]
tmp = args.out.with_suffix(".part.mp4")
with Popen(list(map(str, cmd)), stdout=-1) as src:
    run(
        [
            "ffmpeg",
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "rawvideo",
            "-pixel_format",
            "rgba",
            "-video_size",
            f"{w}x{h}",
            "-framerate",
            str(fps),
            "-i",
            "-",
            "-an",
            "-vf",
            "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
            "-colorspace",
            "bt709",
            "-color_trc",
            "bt709",
            "-color_primaries",
            "bt709",
            "-c:v",
            "libx264",
            "-preset",
            args.preset,
            "-crf",
            "14",
            "-movflags",
            "+faststart",
            str(tmp),
        ],
        stdin=src.stdout,
        check=True,
    )
    assert src.wait() == 0
streams = json.loads(
    check_output(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(tmp)])
)["streams"]
assert len(streams) == 1
s = streams[0]
assert (
    s["codec_type"],
    s["width"],
    s["height"],
    s["avg_frame_rate"],
    int(s["nb_frames"]),
) == ("video", w, h, "24/1", d["frames"])
tmp.replace(args.out)
if not args.preview and args.out == Path("shot.mp4"):
    Path("timing.json").write_text(json.dumps(d, indent=2) + "\n")
print(f"{w} × {h}, {s['nb_frames']} frames, {duration:.6f} seconds, no audio.")
