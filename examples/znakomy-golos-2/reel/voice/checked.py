"""Revoice weak onset consonants using only speech pauses and phonetic stress."""

import json

import numpy as np
import soundfile as sf
from make import SR, gain, lines, measure, pieces, prep, synth, words, zero

parts = json.load(open("parts.json"))
repls = {
    ("R7", 2): lambda s: ", " + s,
    ("R8", 1): lambda s: s.replace("как дать", "как, дать"),
    ("R19", 1): lambda s: "в-семь+е, о ск+отте п+омнили.",
    ("R14", 3): lambda s: ", " + s,
    ("R39", 2): lambda s: "…" + s,
}
full, rate = sf.read("voice.wav", dtype="float32")
assert rate == SR
review = []
for p in parts:
    key = p["line_id"], p["part"]
    if key not in repls:
        continue
    n = int(p["line_id"][1:])
    old = pieces(n, next(l for l in lines if l["line_id"] == p["line_id"])["text"])[
        p["part"] - 1
    ]
    s = repls[key](old)
    assert words(s) == words(old)
    x = synth(s, "aidar")
    target = round((p["end"] - p["start"]) * SR)
    on, off, _ = measure(x)
    speed = (off - on) / target
    opts = []
    for i in range(4):
        a, pre, post = prep(x, speed, gain.get(n, 0))
        ratio = (a.size - pre - post) / target
        opts.append((abs(1 - ratio), speed, a))
        if abs(1 - ratio) <= 0.01:
            break
        speed *= ratio
    err, speed, y = min(opts, key=lambda t: t[0])
    outlen = target + pre + post
    y = np.interp(np.linspace(0, y.size - 1, outlen), np.arange(y.size), y).astype(
        "float32"
    )
    excess = np.maximum(0.0, np.abs(y) - 0.71)
    y = np.where(excess > 0, np.sign(y) * (0.71 + 0.16 * np.tanh(excess / 0.16)), y)
    start = round(p["start"] * SR) - pre
    full[start : start + outlen] = y
    review += [y, zero(0.45)]
    print(key, round(speed, 4), round(err, 5), s, flush=True)
sf.write("voice-checked.wav", full, SR, subtype="PCM_24")
sf.write("review.wav", np.concatenate(review), SR)
