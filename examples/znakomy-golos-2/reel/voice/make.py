"""Local Russian scratch narration, sentence precision. All work products under this directory."""

import hashlib
import inspect
import json
import os
import re
import subprocess
import sys

from script import ROOT, after, between, gain, lines, pace, pieces, story, words

os.chdir(ROOT)
for env in ("TORCH_HOME", "XDG_CACHE_HOME", "TMPDIR", "NUMBA_CACHE_DIR"):
    os.environ[env] = str(ROOT)
import numpy as np
import soundfile as sf

SR = 48000
M = "v5_ru.pt"
model = None


def load():
    global model
    if model is None:
        import torch

        torch.set_num_threads(4)
        torch.manual_seed(31503)
        model = torch.package.PackageImporter(M).load_pickle("tts_models", "model")
        print(model.speakers, inspect.signature(model.apply_tts), flush=True)
    return model


def synth(text, speaker):
    folder = ROOT / "synth"
    folder.mkdir(exist_ok=True)
    key = hashlib.sha256((M + "|" + speaker + "|" + text).encode()).hexdigest()[:18]
    out = folder / (speaker + "-" + key + ".wav")
    if not out.exists():
        import torch

        with torch.inference_mode():
            ret = load().apply_tts(
                text=text.lower(),
                speaker=speaker,
                sample_rate=SR,
                put_accent=True,
                put_yo=True,
            )
        y = ret.detach().cpu().numpy().reshape(-1)
        assert len(y) > SR * 0.2 and np.isfinite(y).all()
        sf.write(out, y, SR, subtype="FLOAT")
    y, sr = sf.read(out, dtype="float32")
    assert sr == SR
    return y


def render(x, speed):
    filt = "highpass=f=54:p=2"
    if abs(speed - 1) > 0.001:
        filt += ",atempo=" + str(round(speed, 6))
    return np.frombuffer(
        subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-f",
                "f32le",
                "-ar",
                str(SR),
                "-ac",
                "1",
                "-i",
                "-",
                "-af",
                filt,
                "-f",
                "f32le",
                "-ar",
                str(SR),
                "-ac",
                "1",
                "-",
            ],
            input=x.tobytes(),
            stdout=subprocess.PIPE,
            check=True,
        ).stdout,
        dtype="<f4",
    ).copy()


def measure(x):
    block = SR // 200
    rms = np.sqrt(np.mean(x[: x.size // block * block].reshape(-1, block) ** 2, axis=1))
    mask = np.where(rms > max(0.00027, rms.max() * 0.0029))[0]
    if len(mask) < 16:
        raise ValueError("weak signal")
    on, off = int(mask[0]) * block, int(mask[-1] + 1) * block
    baseline = np.mean(rms[rms > rms.max() * 0.045] ** 2) ** 0.5
    return on, off, baseline


def prep(x, speed, db):
    # Preserve initial consonants and quiet phrase endings. The 5 ms ramps fall in room tone.
    x = render(np.concatenate((zero(0.11), x, zero(0.19))), speed)
    on, off, level = measure(x)
    y = x[on - int(0.038 * SR) : off + int(0.053 * SR)].copy()
    y *= 10 ** ((-18.3 + db) / 20) / level
    y[: SR // 100] *= np.linspace(0, 1, SR // 100)
    y[-SR // 100 :] *= np.linspace(1, 0, SR // 100)
    return y, int(0.038 * SR), int(0.053 * SR)


def zero(t):
    return np.zeros(round(t * SR), dtype="float32")


def secs(i):
    return round(i / SR, 6)


def dumps(file, data):
    tmp = file + ".tmp"
    open(tmp, "w").write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    os.replace(tmp, file)


def audition():
    for who in ["eugene", "aidar"]:
        take = []
        for n in (1, 6, 25, 26, 34, 19, 65, 72, 74):
            line = next(l for l in lines if l["line_id"] == "R" + str(n))
            ps = pieces(n, line["text"])
            p = ps[1] if n == 19 else ps[0]
            x = synth(p, who)
            a, b, level = measure(x)
            take.extend([x[max(0, a - 2400) : b + 3000], zero(0.42)])
            print(who, n, round((b - a) / SR, 2), p, flush=True)
        sf.write(who + ".wav", np.concatenate(take), SR)


def compose(speaker, base=1.0):
    result = []
    parts = []
    chunks = []
    onset = round(0.6 * SR)
    cursor = 0
    for line in lines:
        lid = line["line_id"]
        n = int(lid[1:])
        source = line["text"]
        original = re.split(r"(?<=[.!?])\s+|(?<=фразы,)\s+(?=так что)", source)
        texts = pieces(n, source)
        assert len(original) == len(texts) and " ".join(original) == source
        first = onset
        for j, (p, o) in enumerate(zip(texts, original)):
            assert words(o) == words(p), (n, o, p)
            x = synth(p, speaker)
            speed = base * pace.get(n, 1.0)
            if n == 14 and j == 2:
                speed *= 1.045
            if n == 6 and j == 1:
                speed *= 1.025
            if n == 34 and j != 0:
                speed *= 1.022
            if n == 29 and j == 2:
                speed *= 1.015
            y, pre, post = prep(x, speed, gain.get(n, 0))
            end = onset + y.size - pre - post
            chunks.extend([np.zeros(onset - cursor - pre, dtype="float32"), y])
            cursor = end + post
            parts.append(
                {
                    "line_id": lid,
                    "part": j + 1,
                    "start": secs(onset),
                    "end": secs(end),
                    "text": o,
                }
            )
            onset = end + round(
                (between[n][j] if j + 1 < len(texts) else after[n]) * SR
            )
        result.append(dict(line_id=lid, start=secs(first), end=secs(end), text=source))
        print(
            lid,
            round(first / SR, 3),
            round(end / SR, 3),
            round((end - first) / SR, 3),
            flush=True,
        )
        if n in [33, 43, 58, 74]:
            dumps("progress.json", parts)
    chunks.append(np.zeros(onset - cursor, dtype="float32"))
    mono = np.concatenate(chunks)
    assert len(mono) == onset and len(result) == len(lines)
    assert all(e["end"] > e["start"] for e in parts)
    # Transparent soft ceiling confined to the highest peaks.
    excess = np.maximum(0.0, np.abs(mono) - 0.71)
    limited = np.count_nonzero(excess)
    mono = np.where(
        excess > 0, np.sign(mono) * (0.71 + 0.16 * np.tanh(excess / 0.16)), mono
    )
    sf.write("voice.wav", mono, SR, subtype="PCM_24")
    dumps("timings.json", result)
    dumps("parts.json", parts)
    wordcount = sum(
        len(re.findall(r"[а-яё]+(?:-[а-яё]+)*", l["text"].lower())) for l in lines
    )
    spoken = sum(e["end"] - e["start"] for e in parts)
    meta = dict(
        speaker=speaker,
        story_revision=story["revision"],
        wordcount=wordcount,
        lines=len(result),
        parts=len(parts),
        duration=secs(onset),
        speech_s=round(spoken, 3),
        wpm=round(wordcount * 60 / secs(onset), 1),
        active_wpm=round(wordcount * 60 / spoken, 1),
        peak_dbfs=round(float(20 * np.log10(abs(mono).max())), 2),
        limited_fraction=round(limited / len(mono), 7),
    )
    print(meta, flush=True)
    dumps("meta.json", meta)


if __name__ == "__main__":
    if "--audition" in sys.argv:
        audition()
    else:
        compose(
            sys.argv[1] if len(sys.argv) > 1 else "aidar",
            float(sys.argv[2]) if len(sys.argv) > 2 else 1.0,
        )
