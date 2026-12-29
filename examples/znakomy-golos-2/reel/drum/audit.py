#!/usr/bin/env python3
"""Check film dimensions and the cylindrical transform at every half-degree."""

import json
import math
import os
import subprocess
import sys
from math import sin, tau
from pathlib import Path

os.chdir(Path(__file__).resolve().parent)
sys.path.insert(0, str(Path.cwd().parent))
from master import drum_timing

d = json.loads(Path("timing.json").read_text())
assert d == drum_timing(), "Обновите кадры модели по текущему мастеру"
speed = min(0.265, max(0.203, 1.02 / (d["voice"] - d["start"] - 0.31)))


def turns(t):
    x = max(0, t - d["start"])
    return speed * (0.5 * x * x / 0.62 if x < 0.62 else x - 0.31)


start = turns(d["voice"])
end = turns(d["stop"])


def ease(x):
    u = max(0, min(1, x))
    return u * u * (3 - 2 * u)


def wave(u):
    a = tau * (u - start)
    return (
        0.045
        * ease((u - start) / 0.092)
        * ease((end - u) / 0.08)
        * (0.75 + 0.25 * sin(a * 3.73))
        * (
            0.76 * sin(a * 15.4 + 0.68 * sin(a * 2.3))
            + 0.18 * sin(a * 30.8 + 0.7)
            + 0.06 * sin(a * 47.3)
        )
    )


def point(current, written):
    x = wave(written) - 0.30 * (current - written)
    theta = (current - written) * tau
    return x, math.cos(theta), sin(theta)


samples = [j / 720 for j in range(int(end * 720) + 1)]
gap = []
for u in samples:
    x, y, z = point(u, u)
    assert abs(x - wave(u)) < 1.0e-8 and abs(y - 1) < 1.0e-8 and abs(z) < 1.0e-8
    assert abs(x - (0.85 - 0.30 * u)) < 1.76
    if u >= 1:
        x0, y0, z0 = point(u, u - 1)
        assert abs(y - y0) + abs(z - z0) < 1.0e-8
        gap.append(x - x0)
    # Invert projection as implemented by the PAPER shader.
    for a in (0.0, 0.21, 0.61, 1.0, 1.25, 1.46, 2.0):
        if u < a:
            continue
        x, y, z = point(u, u - a)
        partial = math.atan2(z, y) / tau % 1
        found = u - partial - round(-x / 0.30 - partial)
        assert abs(found - (u - a)) < 1.0e-7
assert min(gap) > 0.21
stream = json.loads(
    subprocess.check_output(
        [
            "ffprobe",
            "-v",
            "error",
            "-of",
            "json",
            "-show_streams",
            "-count_frames",
            "shot.mp4",
        ]
    )
)["streams"]
assert len(stream) == 1
s = stream[0]
assert (
    s["codec_type"],
    s["width"],
    s["height"],
    s["avg_frame_rate"],
    int(s["nb_read_frames"]),
) == ("video", 1920, 1080, "24/1", d["frames"])
checks = dict(
    frames=d["frames"],
    seconds=d["frames"] / 24,
    video_only=True,
    first_rotation=round(start, 5),
    turns_at_lift=round(end, 5),
    min_neighbor_distance=round(min(gap), 6),
    points=len(samples),
    first_contact=d["start"],
    vibration=d["voice"],
    lift=d["stop"],
)
Path("check.json").write_text(json.dumps(checks, indent=2) + "\n")
print(checks)
