"""Align an approved Russian script to a spoken track without changing either one.

Python 3.10+, NumPy, FFmpeg, whisper.cpp (-ojf -sow -ml 28 -nfa -dtw large.v3.turbo).
The prior recording, if available, supplies text units only. Its times are never read.
"""

import argparse
import difflib
import hashlib
import json
import math
import re
import subprocess
from pathlib import Path

import numpy as np


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def save(p, data):
    p.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def sha256(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def text_parts(lines, template):
    groups = {}
    if template:
        for p in load(template):
            groups.setdefault(p["line_id"], []).append(p["text"])
        if list(groups) != [line["line_id"] for line in lines]:
            raise ValueError("The text-unit template belongs to another edition")
    out = []
    for row in lines:
        line, text = row["line_id"], row["text"]
        pieces = (
            groups.get(line)
            if template
            else re.split(r"(?<=[.!?])\s+", text)
        )
        if " ".join(pieces) != text:
            raise ValueError(f"Mismatched text units for {line}")
        out.extend(dict(line_id=line, part=i, text=s) for i, s in enumerate(pieces, 1))
    return out


TOKEN = re.compile(r"[а-яa-z0-9]+")
VOWEL = re.compile("[аеёиоуыэюя]")


def clean(text):
    return text.lower().replace("ё", "е")


def syllables(text):
    return len(VOWEL.findall(clean(text)))


def anchors(asr):
    """Timed text from whisper.cpp. DTW units are hundredths of a second."""
    words, times, flags = [], [], []
    for seg in asr["transcription"]:
        start, end = [seg["offsets"][k] / 1000 for k in ("from", "to")]
        tokens = [t for t in seg.get("tokens", []) if not t["text"].startswith("[_")]
        text = clean(seg["text"])
        stream = "".join(clean(t["text"]) for t in tokens)
        stamps = np.repeat(
            [t.get("t_dtw", -1) / 100 for t in tokens], [len(t["text"]) for t in tokens]
        )
        for m in TOKEN.finditer(text):
            t = -1
            if stream == text:
                points = np.unique(stamps[m.start() : m.end()])
                valid = points[(points >= max(0, start - 1.5)) & (points <= end + 2.0)]
                if len(valid):
                    t = float(np.mean(valid))
            strong = t >= 0
            if not strong:
                t = start + (end - start) * (m.start() + m.end()) / (2 * len(text))
            words.append(m.group())
            times.append(t)
            flags.append(strong)
    if len(words) == 0:
        raise ValueError("No speech recognized")
    return words, np.array(times), np.array(flags)


def correspondence(parts, heard, stamps, precise, duration):
    reference, owner, xyz, boundaries = [], [], [], []
    for i, p in enumerate(parts):
        start = len(reference)
        tokens = TOKEN.findall(clean(p["text"]))
        if not tokens:
            raise ValueError(p)
        reference.extend(tokens)
        owner.extend([i] * len(tokens))
        boundaries.append((start, len(reference)))
    # Map repeated dialogue in narrative order. ASR guesses do not overwrite the script.
    mapped = np.full(len(reference), -1, dtype=int)
    for op, lo, hi, a, b in difflib.SequenceMatcher(
        None, reference, heard, autojunk=False
    ).get_opcodes():
        if op == "equal":
            mapped[lo:hi] = np.arange(a, b)
        else:
            i = owner[min(lo, len(owner) - 1)]
            j = owner[min(max(lo, hi - 1), len(owner) - 1)]
            xyz.append(
                dict(
                    line=parts[i]["line_id"],
                    part=parts[i]["part"],
                    through=parts[j]["line_id"],
                    kind=op,
                    time=round(float(stamps[min(a, len(stamps) - 1)]), 3),
                    source=" ".join(reference[lo:hi]),
                    heard=" ".join(heard[a:b]),
                )
            )
    ok = mapped >= 0
    if ok.mean() < 0.55:
        raise ValueError(
            f"Insufficient overlap with this recording ({ok.mean():.1%}). Verify the script and ASR."
        )
    weights = np.array([max(0.45, syllables(x)) for x in reference])
    pos = weights.cumsum() - weights / 2
    matched = np.nonzero(ok)[0]
    t = np.interp(
        pos,
        np.r_[0, pos[matched], weights.sum()],
        np.r_[0, stamps[mapped[matched]], duration],
    )
    # A failed DTW token can fall at a distant timestamp. Suppress isolated regressions.
    lag = np.r_[0, t[:-1]]
    lead = np.r_[t[1:], duration]
    bad = (t < lag - 0.35) | (t > lead + 0.35)
    if bad.any() and (~bad).any():
        t[bad] = np.interp(pos[bad], pos[~bad], t[~bad])
    strong = ok & precise[np.maximum(0, mapped)] & (~bad)
    info = [
        dict(
            token=w,
            line=parts[o]["line_id"],
            part=parts[o]["part"],
            time=round(float(t[k]), 3),
            exact=bool(ok[k]),
            dtw=bool(strong[k]),
        )
        for k, (w, o) in enumerate(zip(reference, owner))
    ]
    return boundaries, weights, t, ok, strong, xyz, info


def waveform(path):
    samples = np.frombuffer(
        subprocess.check_output(
            [
                "ffmpeg",
                "-v",
                "error",
                "-nostdin",
                "-i",
                str(path),
                "-map",
                "0:a:0",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-f",
                "f32le",
                "-",
            ]
        ),
        dtype="<f4",
    )
    if samples.size < 1600:
        raise ValueError("No usable samples")
    duration = len(samples) / 16000
    framed = np.pad(samples, (0, -len(samples) % 80)).reshape(-1, 80)
    level = np.sqrt(np.mean(framed**2, axis=1))
    threshold = max(
        0.000055,
        min(
            0.006,
            float(np.quantile(level, 0.95)) * 0.00195
            + 3 * float(np.quantile(level, 0.05)),
        ),
    )
    loud = level > threshold
    if not loud.any():
        raise ValueError("Silent audio")
    # Remove isolated clicks, then close holes < 20 ms.
    loud &= np.convolve(loud.astype(int), np.ones(7), mode="same") >= 3
    if not loud.any():
        raise ValueError("No stable speech")
    ons = np.flatnonzero(loud)
    first, last = ons[0] / 200, min(duration, (ons[-1] + 1) / 200)
    pairs = np.flatnonzero(np.diff(ons) >= 10)
    pauses = np.array([((ons[i] + 1) / 200, ons[i + 1] / 200) for i in pairs]).reshape(
        -1, 2
    )
    elapsed = np.arange(len(level) + 1) / 200
    for a, b in pauses:
        if b - a > 0.10:
            ia, ib = round(a * 200), round(b * 200)
            elapsed[ia:ib] = elapsed[ia]
            elapsed[ib:] -= b - a
    return duration, float(first), float(last), level, pauses, elapsed, threshold


def solve(
    parts, bounds, weights, t, matched, strong, level, pauses, elapsed, first, last
):
    """Shortest monotone path over acoustic gaps with an independent local tempo prior."""

    def active(x):
        return elapsed[min(len(elapsed) - 1, round(x * 200))]

    rate = float(weights.sum() / (active(last) - active(first)))

    def piece_cost(k, s, e):
        if e - s < 0.115:
            return math.inf
        dt = active(e) - active(s)
        a, b = bounds[k]
        expected = 0.88 * weights[a:b].sum() / rate + 0.12 * (
            0.16 + syllables(parts[k]["text"]) / rate
        )
        deviation = abs(dt - expected) / (0.165 + 0.23 * expected)
        penalty = 0.71 * min(deviation**2, 3 * deviation)
        if dt < max(0.12, 0.34 * expected):
            penalty += 10
        return penalty

    # Pause pairs are [previous phrase end, next phrase start].
    levels = [[(0.0, (0.0, first), -1, "in", 0.0)]]
    for k in range(1, len(parts)):
        j = bounds[k][0]
        dtw = bool(strong[j - 1] and strong[j])
        margin = 0.24 if dtw else 0.58
        left, right = float(t[j - 1]), float(t[j])
        # DTW points lie within the last and next lexical units, not necessarily at their centres.
        x0 = left + min(0.32, weights[j - 1] / (rate * 2.5))
        x1 = right - min(0.32, weights[j] / (rate * 2.5))
        center = (x0 + x1) / 2
        candidates = []
        for s, e in pauses:
            if e < left - 1.9 or s > right + 1.9:
                continue
            # A plausible gap is long enough, starts after the last word, ends before the next.
            overflow = max(0.0, left - 0.04 - s) + max(0.0, e - right - 0.04)
            deviation = math.hypot(x0 - s, x1 - e)
            local = (
                0.54 * deviation / margin
                + 1.8 * overflow / margin
                + 0.65 * abs(center - (s + e) / 2) / margin
            )
            local += 2.8 * max(0, 0.34 - e + s) / 0.34 - min(0.8, e - s)
            candidates.append((s, e, local, "gap"))
        # Continuous delivery may have no clean gap. Prefer a local energy dip and mark for review.
        for shift in [0.0, -0.37, 0.37]:
            i = round((center + shift) * 200)
            lo, hi = max(0, i - 40), min(len(level), i + 41)
            if lo >= hi:
                continue
            ix = lo + np.argmin(
                level[lo:hi] + 0.002 * np.abs(np.arange(lo, hi) - i) / 40
            )
            x = ix / 200
            candidates.append((x, x, 3.8 + abs(x - center) / margin, "dip"))
        fresh = []
        for s, e, local, method in candidates:
            score, index = min(
                (prev[0] + piece_cost(k - 1, prev[1][1], s) + local, i)
                for i, prev in enumerate(levels[-1])
            )
            if math.isfinite(score):
                fresh.append((score, (float(s), float(e)), index, method, center))
        if not fresh:
            raise ValueError(
                f"No acoustic match around {parts[k]['line_id']}.{parts[k]['part']}"
            )
        levels.append(fresh)
    score, index = min(
        (prev[0] + piece_cost(len(parts) - 1, prev[1][1], last), i)
        for i, prev in enumerate(levels[-1])
    )
    if not math.isfinite(score):
        raise ValueError("No acoustic match at the end")
    selected = [(last, last, "out", last)]
    for stage in reversed(levels):
        _, (s, e), index, method, center = stage[index]
        selected.append((s, e, method, center))
    selected.reverse()
    return selected, rate


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("audio", type=Path)
    p.add_argument(
        "recognized",
        type=Path,
        help="whisper-cli JSON, preferably including DTW token timestamps",
    )
    p.add_argument("out", type=Path)
    p.add_argument(
        "--story",
        type=Path,
        required=True,
    )
    p.add_argument("--template", type=Path)
    p.add_argument(
        "--overrides",
        type=Path,
        help='Manual corrections after listening, e.g. {"R2.1":{"start":1.25}}',
    )
    args = p.parse_args()
    script = load(args.story)
    parts = text_parts(script["lines"], args.template)
    duration, first, last, level, gaps, active, threshold = waveform(args.audio)
    asr = load(args.recognized)
    heard, asr_times, precise = anchors(asr)
    bounds, weights, t, ok, strong, diffs, labels = correspondence(
        parts, heard, asr_times, precise, duration
    )
    cuts, rate = solve(
        parts, bounds, weights, t, ok, strong, level, gaps, active, first, last
    )
    checks = []
    rows = []
    ranges = []
    overrides = load(args.overrides) if args.overrides else {}
    previous = 0.0
    for k, piece in enumerate(parts):
        key = f"{piece['line_id']}.{piece['part']}"
        patch = overrides.pop(key, {})
        if set(patch) - {"start", "end"}:
            raise ValueError(f"Invalid manual fields at {key}")
        s = round(patch.get("start", cuts[k][1]), 3)
        e = round(patch.get("end", cuts[k + 1][0]), 3)
        if not previous <= s < e <= round(duration, 3):
            raise ValueError(f"Invalid order at {key}: {previous=} {s=} {e=}")
        a, b = bounds[k]
        d = e - s
        voiced = syllables(piece["text"])
        pace = voiced / d
        flags = []
        if k and (cuts[k][2] == "dip" or s - previous < 0.10):
            flags.append("no_distinct_gap")
        if k and abs(cuts[k][3] - (s + previous) / 2) > 0.5:
            flags.append("asr_boundary")
        if k and (s - previous) > 2.5:
            flags.append("long_pause")
        if ok[a:b].mean() < 0.6:
            flags.append("weak_match")
        if np.any(strong[a:b] & ((t[a:b] < s - 0.18) | (t[a:b] > e + 0.18))):
            flags.append("asr_outside")
        if not 2.25 <= pace <= 8.5:
            flags.append("unusual_rate")
        rec = dict(
            key=key,
            start=s,
            end=e,
            gap=round(s - previous, 3),
            pace=round(pace, 1),
            source=piece["text"],
            method="manual" if patch else cuts[k][2],
            dtw=round(float(strong[a:b].mean()), 2),
            flags=flags,
        )
        ranges.append(rec)
        if flags:
            checks.append(rec)
        rows.append(
            dict(
                line_id=piece["line_id"],
                part=piece["part"],
                start=s,
                end=e,
                text=piece["text"],
            )
        )
        previous = e
    if overrides:
        raise ValueError(f"Unknown corrections: {list(overrides)}")
    timings = []
    for line in script["lines"]:
        subset = [r for r in rows if r["line_id"] == line["line_id"]]
        timings.append(
            dict(
                line_id=line["line_id"],
                start=subset[0]["start"],
                end=subset[-1]["end"],
                text=line["text"],
            )
        )
    summary = dict(
        revision=script["revision"],
        duration=round(duration, 6),
        line_count=len(timings),
        part_count=len(rows),
        reference_words=len(t),
        matched_words=int(ok.sum()),
        dtw_words=int(strong.sum()),
        differences=len(diffs),
        checks=len(checks),
        leading=timings[0]["start"],
        trailing=round(duration - timings[-1]["end"], 3),
    )
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    save(
        out / "report.json",
        dict(
            **summary,
            sha256=sha256(args.audio),
            asr_sha256=sha256(args.recognized),
            threshold_db=round(20 * math.log10(threshold), 2),
            rate=round(rate, 2),
            checks_needed=checks,
            discrepancies=diffs,
        ),
    )
    save(out / "parts.json", rows)
    save(out / "timings.json", timings)
    save(out / "boundaries.json", ranges)
    save(out / "words.json", labels)
    print(json.dumps(summary, ensure_ascii=False))
    for r in checks:
        print(
            f"{r['key']} {r['start']:.3f} {r['gap']:.3f}",
            ",".join(r["flags"]),
            r["source"][:64],
        )
    for r in diffs:
        print(
            f"{r['line']}.{r['part']} {r['time']:.3f} {r['source']!r} => {r['heard']!r}"
        )


if __name__ == "__main__":
    main()
