"""Validate sample boundaries and align a local Russian recognition pass with the source."""

import difflib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from script import ROOT, after, between, lines

os.chdir(ROOT)


def load(name):
    return json.loads(Path(name + ".json").read_text())


def save(name, obj):
    Path(name + ".json").write_text(
        json.dumps(obj, ensure_ascii=False, indent=2) + "\n"
    )


audio, sr = sf.read("voice-checked.wav", dtype="float32")
assert sr == 48000 and audio.ndim == 1
assert np.all(np.isfinite(audio)) and np.max(abs(audio)) < 0.95
seg = load("parts")
tim = load("timings")
stats = load("meta")
assert [s["line_id"] for s in tim] == [l["line_id"] for l in lines]
assert [s["text"] for s in tim] == [l["text"] for l in lines]
assert round(stats["duration"] * sr) == len(audio)
assert seg[0]["start"] == 0.6
assert round(len(audio) / sr - seg[-1]["end"], 3) == after[74]


def segment(t):
    return audio[round(t["start"] * sr) : round(t["end"] * sr)]


for t in tim:
    subs = [p for p in seg if p["line_id"] == t["line_id"]]
    assert " ".join(p["text"] for p in subs) == t["text"]
    assert [p["part"] for p in subs] == list(range(1, len(subs) + 1))
    assert subs[0]["start"] == t["start"] and subs[-1]["end"] == t["end"]
for a, b in ((25, 60), (26, 61)):
    pair = [segment(t) for t in tim if t["line_id"] in ("R" + str(a), "R" + str(b))]
    assert np.array_equal(pair[0], pair[1]), (a, b)
report = []
for i, p in enumerate(seg):
    n = int(p["line_id"][1:])
    x = segment(p)
    j = p["part"] - 1
    next_on = seg[i + 1]["start"] if i < len(seg) - 1 else len(audio) / sr
    expected = between[n][j] if j < len(between.get(n, [])) else after[n]
    assert abs(next_on - p["end"] - expected) < 1e-5, (p, expected)
    gap = audio[round((p["end"] + 0.056) * sr) : round((next_on - 0.04) * sr)]
    assert np.all(gap == 0)
    rms = np.sqrt(np.mean(x[: len(x) // 480 * 480].reshape(-1, 480) ** 2, axis=-1))
    internal = (
        max(np.diff(np.r_[0, np.flatnonzero(rms > 0.001), len(rms)])) * 0.01 - 0.01
    )
    syllables = len(re.findall("[ауеыяоэёию]", p["text"].lower()))
    obs = dict(
        part=f"{p['line_id']}.{p['part']}",
        start=p["start"],
        duration=round(len(x) / sr, 3),
        max_internal_quiet_s=round(float(internal), 3),
        syllables_s=round(syllables * sr / len(x), 2),
        rms_dbfs=round(float(10 * np.log10(np.mean(x * x))), 2),
        peak_dbfs=round(float(20 * np.log10(np.max(abs(x)))), 2),
    )
    report.append(obs)
    if internal > 0.63 or obs["syllables_s"] > 7.6 or obs["syllables_s"] < 2.5:
        print(obs, p["text"])
save("measurements", report)
print(
    "Verified",
    len(seg),
    "parts and",
    len(tim),
    "unchanged lines. All pauses and repeated dialogue exact.",
    flush=True,
)
if "--recognize" in sys.argv:
    m = Path(os.environ["WHISPER_MODEL"])
    subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            "voice-checked.wav",
            "-ar",
            "16000",
            "-ac",
            "1",
            "-c:a",
            "pcm_s16le",
            "asr-input.wav",
        ],
        check=True,
    )
    with open("recognition.log", "w") as f:
        subprocess.run(
            [
                "whisper-cli",
                "-m",
                str(m),
                "-t",
                "5",
                "-ng",
                "-l",
                "ru",
                "-bs",
                "1",
                "-bo",
                "1",
                "-nf",
                "-oj",
                "-of",
                "recognition",
                "-f",
                "asr-input.wav",
            ],
            check=True,
            stdout=f,
            stderr=subprocess.STDOUT,
        )
if Path("recognition.json").exists():

    def normalize(s):
        s = s.lower().replace("ё", "е")
        return re.findall(r"[а-я0-9]+", s)

    refs = [(word, s) for s in seg for word in normalize(s["text"])]
    hyp = " ".join(s["text"] for s in load("recognition")["transcription"])
    a = [r[0] for r in refs]
    b = normalize(hyp)
    diff = []
    for kind, i1, i2, j1, j2 in difflib.SequenceMatcher(
        None, a, b, autojunk=False
    ).get_opcodes():
        if kind == "equal":
            continue
        s = refs[min(i1, len(refs) - 1)][1]
        err = dict(
            line=s["line_id"],
            part=s["part"],
            time=s["start"],
            kind=kind,
            source=" ".join(a[i1:i2]),
            heard=" ".join(b[j1:j2]),
        )
        diff.append(err)
        print(err)
    print(len(diff), "recognition differences to review")
    save("differences", diff)
