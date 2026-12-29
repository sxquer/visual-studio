import hashlib
import json
import math
import subprocess
import sys
import time
import wave
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from scenes import (
    VO,
    F,
    H,
    Image,
    ImageDraw,
    W,
    book,
    contract,
    cv,
    ease,
    intro,
    mix,
    patent_scene,
    proof,
    scan,
    sheet_scene,
    snow,
    speed,
    typ,
)

D = Path("clips")
D.mkdir(exist_ok=True)


def read(s):
    return json.loads((VO / (s + ".json")).read_text())


times = read("timings")
parts = read("parts")
T = {int(r["line_id"][1:]): r for r in times}
P = {(int(r["line_id"][1:]), r["part"] - 1): r for r in parts}


def st(n):
    return T[n]["start"]


def end(n):
    return T[n]["end"]


def at(n, i, p=0):
    h = P[(n, i)]
    return mix(h["start"], h["end"], p)


def fr(x):
    return round(x * F)


@dataclass
class Cut:
    id: str
    fn: object
    lo: int
    hi: int
    cue: int
    key: int

    @property
    def length(self):
        return (self.hi - self.lo) / F

    def __call__(self, n):
        return st(n) - self.lo / F

    def part(self, n, i, p=None):
        return at(n, i) - self.lo / F


def cut(code, fn, a, b, cue, t):
    assert st(cue) - 0.01 <= t <= end(cue) + 0.01, (cue, t)
    return Cut(code, fn, fr(a), fr(b), cue, fr(t))


with wave.open(str(VO / ("voice-checked.wav")), "rb") as w:
    frames = math.ceil(w.getnframes() / w.getframerate() * F)
anchors = [
    cut("A1", intro, 0.17, end(2) + 0.3, 2, at(2, 1, 0.62)),
    cut("A2", contract, st(6) - 0.24, end(28) + 0.42, 28, at(28, 3, 0.25)),
    cut("A3", patent_scene, st(8) - 0.26, st(32), 8, at(8, 0, 0.51)),
    cut("A4", "drum", st(32), end(33) + 0.49, 33, at(33, 0, 0.67)),
    cut("A5", sheet_scene, st(34) - 0.35, at(34, 2) - 0.15, 34, at(34, 1, 0.1)),
    cut("A6", book, at(38, 1) - 0.28, st(11) - 0.3, 38, at(38, 1, 0.93)),
    cut("A7", scan, st(11) - 0.3, end(11) + 0.78, 11, at(11, 1, 0.77)),
    cut("A8", speed, max(st(14), end(14) - 2.58), end(45) + 0.37, 44, at(44, 0, 0.46)),
    cut("A9", proof, st(40) - 0.51, at(18, 1) - 0.32, 41, st(41) + 0.1),
    cut("A10", "sheet", st(72) - 0.53, end(74) + 1.58, 73, at(73, 0, 0.34)),
]
gaps = []
pos = 0
for a in anchors:
    if pos < a.lo:
        gaps.append((pos, a.lo))
    assert pos <= a.lo < a.hi <= frames
    pos = a.hi
if pos < frames:
    gaps.append((pos, frames))


def plan():
    print(
        "duration",
        frames / F,
        "frames",
        frames,
        "black",
        sum(hi - lo for lo, hi in gaps) / F,
    )
    for a in anchors:
        print(a.id, a.lo, a.hi, round(a.lo / F, 3), round(a.length, 3), a.key)


def get(a, j, external=None):
    t = j / F
    if callable(a.fn):
        im = a.fn(t, a.length, a)
    else:
        if external is None:
            return None
        ok, m = external.read()
        if not ok:
            raise ValueError((a.id, j, external.get(7)))
        im = Image.fromarray(cv.cvtColor(m, cv.COLOR_BGR2RGB))
        d = ImageDraw.Draw(im)
        if a.id == "A4":
            txt = "Фоноавтограф   /   Модель принципа записи"
        else:
            txt = "Мысленный опыт"
        typ(d, 107, 990, txt, 33, "h", snow, stroke_width=2, stroke_fill=(36, 26, 19))
    liveintro = 0 if a.id in ("A4", "A7") else 0.32 if a.id != "A1" else 0.65
    out = 0 if a.id in ("A3", "A6") else 0.4 if a.id != "A10" else 1.2
    fade = 1.0
    if liveintro and t < liveintro:
        fade = 0.1 + 0.9 * ease(t / liveintro)
    if out and a.length - t < out:
        fade = 0.09 + 0.91 * ease((a.length - t) / out)
    if fade < 1:
        im = Image.blend(Image.new("RGB", (W, H)), im, fade)
    return im


def stills():
    out = Image.new("RGB", (1440, 270 * sum(callable(a.fn) for a in anchors)))
    row = 0
    for a in anchors:
        if not callable(a.fn):
            continue
        for i, u in enumerate([0.15, 0.56, 0.89]):
            j = round((a.hi - a.lo - 1) * u)
            im = get(a, j)
            im.save(D / f"{a.id}_{i}.jpg", quality=92)
            out.paste(
                im.resize((480, 270), Image.Resampling.LANCZOS), (480 * i, 270 * row)
            )
        row += 1
    out.save("study.jpg", quality=92)


def encode(name, n):
    return [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-threads",
        "2",
        "-filter_threads",
        "2",
        "-f",
        "rawvideo",
        "-vcodec",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{W}x{H}",
        "-r",
        str(F),
        "-i",
        "-",
        "-frames:v",
        str(n),
        "-an",
        "-c:v",
        "libx264",
        "-threads",
        "3",
        "-preset",
        "veryfast",
        "-crf",
        "15",
        "-bf",
        "0",
        "-g",
        "48",
        "-pix_fmt",
        "yuv420p",
        "-color_primaries",
        "bt709",
        "-color_trc",
        "bt709",
        "-colorspace",
        "bt709",
        "-vf",
        "scale=out_color_matrix=bt709",
        "-video_track_timescale",
        "24000",
        str(D / name),
    ]


def render(a):
    t0 = time.time()
    n = a.hi - a.lo
    print("start", a.id, n, flush=True)
    cap = None
    if not callable(a.fn):
        srcfile = Path(a.fn) / "shot.mp4"
        assert srcfile.is_file(), srcfile
        cap = cv.VideoCapture(str(srcfile))
        assert abs(cap.get(7) - n) <= 1, (a.id, n, cap.get(7))
    name = a.id + ".mp4"
    with subprocess.Popen(encode(name, n), stdin=subprocess.PIPE) as proc:
        for j in range(n):
            im = get(a, j, cap)
            proc.stdin.write(im.tobytes())
        proc.stdin.close()
        assert proc.wait() == 0
    if cap:
        cap.release()
    print("rendered", a.id, n, round(time.time() - t0, 1), flush=True)


def bl(a, b):
    fn = f"black{a}.mp4"
    n = b - a
    args = encode(fn, n)
    args[args.index("-f") : args.index("-frames:v")] = [
        "-f",
        "lavfi",
        "-i",
        "color=black:s=1920x1080:r=24,format=yuv420p",
    ]
    subprocess.run(args, check=True)
    return fn


def assemble():
    todo = [(a.lo, a.id + ".mp4") for a in anchors]
    with ThreadPoolExecutor(max_workers=3) as pool:
        for pair, fn in zip(gaps, pool.map(lambda g: bl(*g), gaps)):
            todo.append((pair[0], fn))
    (D / "cuts.txt").write_text("".join(f"file '{f}'\n" for _, f in sorted(todo)))
    content = ";FFMETADATA1\ntitle=Знакомый голос   •   Опорные сцены   /   8.2\n"
    for a, row in zip(anchors, json.loads(Path("notes.json").read_text())):
        content += f"[CHAPTER]\nTIMEBASE=1/24\nSTART={a.lo}\nEND={a.hi}\ntitle={row['title']}\n"
    Path("chapters.txt").write_text(content)
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            "clips/cuts.txt",
            "-i",
            str(VO / "voice-checked.wav"),
            "-i",
            "chapters.txt",
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-map_metadata",
            "2",
            "-map_chapters",
            "2",
            "-video_track_timescale",
            "24000",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            "-af",
            "apad",
            "-t",
            str(frames / F),
            "-movflags",
            "+faststart",
            "anchors.mp4",
        ],
        check=True,
    )


def manifest():
    notes = json.loads(Path("notes.json").read_text())
    assert len(notes) == len(anchors)
    for a, obj in zip(anchors, notes):
        obj.update(id=a.id, start=a.lo, end=a.hi, reveal=a.key, cue="R" + str(a.cue))
    data = dict(
        revision="e3441e4325de2982",
        fps=F,
        frames=frames,
        width=W,
        height=H,
        sha256=hashlib.sha256(Path("anchors.mp4").read_bytes()).hexdigest(),
        voice=Path("voice_label.txt").read_text().strip(),
        timings=[{k: r[k] for k in ("line_id", "start", "end")} for r in times],
        anchors=notes,
        gaps=gaps,
    )
    Path("anchors.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    )


if __name__ == "__main__":
    args = sys.argv[1:]
    plan()
    if "stills" in args:
        stills()
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(render, [a for a in anchors if a.id in args or "all" in args]))
    if "assemble" in args:
        assemble()
    if "manifest" in args:
        manifest()
