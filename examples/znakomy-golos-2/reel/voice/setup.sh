#!/bin/sh
set -eu
cd "$(dirname "$0")"
export UV_CACHE_DIR="$PWD/uv-cache" UV_PYTHON_INSTALL_DIR="$PWD/python" UV_TOOL_DIR="$PWD/tools" TMPDIR="$PWD"
test -f .venv/bin/python || uv venv --python 3.12 .venv
uv pip install 'torch>=2.6,<2.10' numpy scipy soundfile omegaconf
test -f v5_ru.pt || curl -fsSL --retry 3 https://models.silero.ai/models/tts/ru/v5_ru.pt -o v5_ru.pt
echo "7ba04d42340fe0398042eed2e0d12d62e23096d626b1b9feff4dcb1309197ab4  v5_ru.pt" | shasum -a 256 -c -
