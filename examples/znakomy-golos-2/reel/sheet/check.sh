#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p scratch
frames=$(python3 -B - <<'PY'
import json, sys, subprocess
sys.path.insert(0, "..")
from master import F, sheet_timing
d = json.load(open("shot.json"))
if d != sheet_timing():
    raise ValueError("План A10 снят с другой разметкой")
streams = json.loads(subprocess.check_output([
    "ffprobe","-v","error","-show_streams","-count_frames","-of","json","shot.mp4"
]))["streams"]
s = streams[0]
assert len(streams) == 1 and s["codec_type"] == "video"
assert (s["width"], s["height"], s["avg_frame_rate"]) == (1920, 1080, f"{F}/1")
assert int(s["nb_read_frames"]) == d["frames"]
first, rest = d["first_visible"] * F, d["rest"] * F
n = d["frames"]
samples = [0, first-3, first-1, first+1] + [first+(rest-first)*p for p in (.1,.2,.35,.5,.7,.9,1)] + [n-1]
def selection(points):
    return "+".join(f"eq(n,{max(0,min(n-1,round(t)))})" for t in points)
print(selection(samples))
print(selection([first/2, (first+rest)/2, (rest+n-1)/2]))
PY
)
ffmpeg -hide_banner -loglevel error -y -i shot.mp4 -vf "select='$(head -n1 <<< "$frames")',scale=480:270,tile=3x4" -frames:v 1 -q:v 2 review.jpg
ffmpeg -hide_banner -loglevel error -y -i shot.mp4 -vf "select='$(tail -n1 <<< "$frames")'" -fps_mode passthrough -q:v 1 scratch/check%01d.jpg
ffmpeg -hide_banner -loglevel error -xerror -i shot.mp4 -f null -
