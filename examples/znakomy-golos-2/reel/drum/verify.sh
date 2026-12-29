#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
python3 -B audit.py
frames=$(python3 -B - <<'PY'
import json
d = json.load(open("timing.json"))
n = d["frames"]
samples = [0, d["membrane"], d["quill"], d["start"], d["voice"], d["moving"], d["line"], d["stop"], (n-1)/24]
print("+".join(f"eq(n,{round(t*24)})" for t in samples))
PY
)
macro=$(python3 -B -c 'import json; print(json.load(open("timing.json"))["line"])')
ffmpeg -hide_banner -loglevel error -y -i shot.mp4 -vf "select='$frames',scale=640:360,tile=3x3" -frames:v 1 -q:v 2 shot-preview.jpg
ffmpeg -hide_banner -loglevel error -y -ss "$macro" -i shot.mp4 -frames:v 1 macro.png
shasum -a 256 shot.mp4 > shot.sha256
ffprobe -v error -show_entries stream=codec_name,avg_frame_rate,duration,nb_frames,pix_fmt,color_space,width,height -of compact shot.mp4
ls -lh shot* macro.png
