#!/usr/bin/env python3
"""R72–74. Match the parent's exact 24 fps delivery. Only write in this folder."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

os.chdir(Path(__file__).resolve().parent)
sys.path.insert(0, str(Path.cwd().parent))
from master import sheet_timing

p = argparse.ArgumentParser()
p.add_argument(
    "--samples", type=int, default=5, help="Shutter samples during the handoff"
)
p.add_argument("--scale", type=float, default=1.38)
a = p.parse_args()
timing = sheet_timing()
name = "shot"
n = timing["frames"]
start = timing["travel_from"]
travel = timing["travel_s"]
print(timing, flush=True)
gpu = [
    "./sheet",
    "1920",
    "1080",
    "0",
    str(n),
    str(n / 24),
    str(start),
    str(travel),
    "24",
    str(a.scale),
    str(a.samples),
]
ffmpeg = [
    "ffmpeg",
    "-hide_banner",
    "-loglevel",
    "error",
    "-y",
    "-threads",
    "2",
    "-filter_threads",
    "2",
    "-f",
    "rawvideo",
    "-vcodec",
    "rawvideo",
    "-pix_fmt",
    "rgba",
    "-s",
    "1920x1080",
    "-r",
    "24",
    "-i",
    "-",
    "-frames:v",
    str(n),
    "-an",
    "-c:v",
    "libx264",
    "-threads",
    "3",
    "-preset",
    "veryfast",
    "-crf",
    "15",
    "-bf",
    "0",
    "-g",
    "48",
    "-pix_fmt",
    "yuv420p",
    "-color_primaries",
    "bt709",
    "-color_trc",
    "bt709",
    "-colorspace",
    "bt709",
    "-vf",
    "scale=out_color_matrix=bt709",
    "-video_track_timescale",
    "24000",
    "-movflags",
    "+faststart",
    name + ".temp.mp4",
]
with subprocess.Popen(gpu, stdout=subprocess.PIPE) as proc:
    subprocess.run(ffmpeg, stdin=proc.stdout, check=True)
    assert proc.wait() == 0
info = json.loads(
    subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_streams", "-of", "json", name + ".temp.mp4"]
    )
)["streams"][0]
assert (
    int(info["nb_frames"]) == n
    and info["r_frame_rate"] == "24/1"
    and info["width"] == 1920
    and info["height"] == 1080
)
Path(name + ".json").write_text(json.dumps(timing, indent=2) + "\n")
os.replace(name + ".temp.mp4", name + ".mp4")
print(f"{name}.mp4 • {n} frames • {info['duration']} s", flush=True)
