"""Две пробы на принятом мастере. Вывод в локальную папку work/rhythm."""

import hashlib
from pathlib import Path

import numpy as np
import parselmouth as pm
import soundfile as sf
from parselmouth.praat import call

base = Path(__file__).resolve().parent
filename = base / "performance.wav"
if (
    hashlib.sha256(filename.read_bytes()).hexdigest()
    != "7cfa823ec70c1b02abca276b4e8dddaac2b30122664e5d7e3721fd0ea9c2a876"
):
    raise ValueError("Таймкоды рассчитаны на другой мастер.")
x, s = sf.read(filename)
out = base / "work" / "rhythm"
out.mkdir(parents=True, exist_ok=True)


def pos(t):
    return round(t * s)


def shape(a, b, segments):
    """Внутри окна плавно изменить длительность без правок контура высоты."""
    src = pm.Sound(x[pos(a) : pos(b)], sampling_frequency=s)
    transform = call(src, "To Manipulation", 0.005, 68, 320)
    curve = call("Create DurationTier", "timing", 0, src.duration)
    points = [(a, 1), (b, 1)]
    for left, onset, end, right, val in segments:
        assert a < left < onset <= end < right < b
        points.extend([(left, 1), (onset, val), (end, val), (right, 1)])
    for t, u in sorted(points):
        call(curve, "Add point", t - a, u)
    call([curve, transform], "Replace duration tier")
    speech = call(transform, "Get resynthesis (overlap-add)").values[0]
    print(a, b, round(len(speech) / s - (b - a), 3), max(abs(speech)))
    return speech


# Время в секундах на исходной дорожке. Каждая правка задаёт начало
# перехода, начало и конец постоянного коэффициента, конец перехода и
# множитель длительности (>1 длиннее). Остальные интервалы сохраняются.
demo = [
    # R27. Два «так».
    (
        74.691,
        81.316,
        [
            (74.721, 78.75, [(77.14, 77.28, 77.945, 78.16, 0.844)]),
            (
                78.845,
                81.232,
                [
                    (79.468, 79.5, 79.573, 79.604, 2.05),
                    (79.788, 79.914, 80.463, 80.562, 0.869),
                ],
            ),
        ],
    ),
    # R14 и R44. Ускорение плёнки и замедление вдвое.
    (
        212.895,
        222.292,
        [
            (
                212.937,
                218.216,
                [
                    (214.972, 215.03, 215.105, 215.162, 1.45),
                    (215.792, 215.991, 217.59, 217.934, 0.85),
                ],
            ),
            (
                218.233,
                222.268,
                [
                    (218.485, 219.096, 219.724, 219.847, 1.101),
                    (219.87, 219.907, 219.981, 220.027, 1.94),
                ],
            ),
        ],
    ),
]
for n, (a, b, changes) in enumerate(demo, 1):
    bits = []
    lo = a
    for start, stop, ops in changes:
        bits.extend([x[pos(lo) : pos(start)], shape(start, stop, ops)])
        lo = stop
    bits.append(x[pos(lo) : pos(b)])
    ref = x[pos(a) : pos(b)]
    new = np.concatenate(bits)
    # Одинаковый запас по пикам для обеих версий.
    gain = min(1.0, 0.97 / max(np.max(np.abs(ref)), np.max(np.abs(new))))
    for suffix, aud in [
        ("ref", ref),
        ("new", new),
        ("ab", np.r_[ref, np.zeros(pos(0.75)), new]),
    ]:
        sf.write(out / f"{n}{suffix}.wav", aud * gain, s, subtype="PCM_24")
