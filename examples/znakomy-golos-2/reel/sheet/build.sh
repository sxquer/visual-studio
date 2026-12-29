#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
ffmpeg -hide_banner -loglevel error -y -i "${ARCHIVE_DIR:-../archivist-proof}/label.jpg" -vf 'transpose=clock' -f rawvideo -pix_fmt rgba label.rgba
clang++ -std=c++17 -O3 -fobjc-arc -framework Foundation -framework Metal sheet.mm -o sheet
