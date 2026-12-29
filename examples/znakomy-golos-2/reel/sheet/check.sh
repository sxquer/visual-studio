#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p scratch
ffprobe -v error -show_entries stream=index,codec_name,width,height,pix_fmt,color_range,color_transfer,color_primaries,color_space,r_frame_rate,time_base,duration,nb_frames -of json shot.mp4
ffmpeg -hide_banner -loglevel error -y -i shot.mp4 -vf "select='eq(n,0)+eq(n,133)+eq(n,141)+eq(n,144)+eq(n,147)+eq(n,155)+eq(n,166)+eq(n,178)+eq(n,187)+eq(n,202)+eq(n,227)+eq(n,325)',scale=480:270,tile=3x4" -frames:v 1 -q:v 2 review.jpg
ffmpeg -hide_banner -loglevel error -y -i shot.mp4 -vf "select='eq(n,6)+eq(n,185)+eq(n,238)'" -fps_mode passthrough -q:v 1 scratch/check%01d.jpg
ffmpeg -hide_banner -loglevel error -xerror -i shot.mp4 -f null -
