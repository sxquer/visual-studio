#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
python3 audit.py
ffmpeg -hide_banner -loglevel error -y -i shot.mp4 -vf "select='eq(n,0)+eq(n,84)+eq(n,151)+eq(n,229)+eq(n,336)+eq(n,398)+eq(n,448)+eq(n,504)+eq(n,546)',scale=640:360,tile=3x3" -frames:v 1 -q:v 2 shot-preview.jpg
ffmpeg -hide_banner -loglevel error -y -ss 20.98 -i shot.mp4 -frames:v 1 macro.png
shasum -a 256 shot.mp4 > shot.sha256
ffprobe -v error -show_entries stream=codec_name,avg_frame_rate,duration,nb_frames,pix_fmt,color_space,width,height -of compact shot.mp4
ls -lh shot* macro.png
