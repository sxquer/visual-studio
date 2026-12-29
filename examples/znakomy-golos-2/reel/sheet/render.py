#!/usr/bin/env python3
"""R72–74. Match the parent's exact 24 fps delivery. Only write in this folder."""

import argparse
import json
import os
import subprocess
from pathlib import Path

os.chdir(Path(__file__).resolve().parent)
p = argparse.ArgumentParser()
p.add_argument("--draft", action="store_true", help="Render a provisional 13.7 s clip")
p.add_argument(
    "--onset", type=float, help="Offset from start R73 to the first sound of ещё"
)
p.add_argument(
    "--samples", type=int, default=5, help="Shutter samples during the handoff"
)
p.add_argument("--scale", type=float, default=1.38)
a = p.parse_args()
if a.draft:
    name = "preview"
    first = 0
    last = round(13.7 * 24)
    start = 5.0
    travel = 3.7
else:
    name = "shot"
    D = {e["line_id"]: e for e in json.loads(Path("../voice/timings.json").read_text())}
    first = round((D["R72"]["start"] - 0.53) * 24)
    last = round((D["R74"]["end"] + 1.58) * 24)
    delay = (
        a.onset
        if a.onset is not None
        else (D["R73"]["end"] - D["R73"]["start"]) * 0.386
    )
    visible = D["R73"]["start"] + delay - first / 24
    stop = D["R74"]["start"] - 0.67 - first / 24
    # Lower right corner first crosses the screen boundary at 15.2% travel time.
    travel = (stop - visible) / (1 - 0.152)
    start = stop - travel
n = last - first
timing = dict(
    first=first,
    cut_before=last,
    frames=n,
    duration=n / 24,
    travel_from=start,
    travel_s=travel,
    first_visible=start + 0.152 * travel,
    rest=start + travel,
)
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
