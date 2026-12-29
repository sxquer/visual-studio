#!/bin/bash
set -eu
cd "$(dirname "$0")"
clang++ -std=c++17 -O3 -fobjc-arc -framework Foundation -framework Metal studio.mm -o studio
