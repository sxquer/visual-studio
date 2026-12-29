"""Хронометраж опорных сцен по принятой фонограмме. Импорт не запускает рендер."""

import argparse
import hashlib
import json
import wave
from pathlib import Path

F = 24
episode = Path(__file__).resolve().parent.parent
audio = episode / "performance.wav"


def digest(path):
    with path.open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


def read(name):
    return json.loads((episode / name).read_text(encoding="utf-8"))


def render_id(data):
    """Рецензия и примечания не влияют на уже отрисованное движение."""
    keys = ("revision", "sha256", "sample_rate", "channels", "duration", "extra_sheet_offset")
    values = {k: data[k] for k in keys}
    values["timings"] = [(r["line_id"], r["start"], r["end"]) for r in data["timings"]]
    values["parts"] = [
        (p["line_id"], p["part"], p["start"], p["end"]) for p in data["parts"]
    ]
    blob = json.dumps(values, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(blob.encode()).hexdigest()


def part_ids(data):
    return [(p["line_id"], p["part"]) for p in data["parts"]]


def checked_performance():
    """Сверить цепочку партитура → исходный дубль → мастер с паузами."""
    source = read("narration.json")
    approved = read("performance.json")
    revision = read("story.json")["revision"]
    if revision != "e3441e4325de2982" or any(
        data["revision"] != revision for data in (source, approved)
    ):
        raise ValueError("Нужна запись редакции 8.2")
    score_id = digest(episode / "score.json")
    if any(data["score_sha256"] != score_id for data in (source, approved)):
        raise ValueError("Партитура изменилась после записи")
    if approved.get("verdict_after") != "pass":
        raise ValueError("Нужен проверенный монтаж речи 2.2.2")
    if approved["source_sha256"] != source["sha256"]:
        raise ValueError("Монтаж относится к другому исходному дублю")
    if part_ids(source) != part_ids(approved):
        raise ValueError("Разметка фрагментов не соответствует исходному дублю")
    if approved["sha256"] != digest(audio):
        raise ValueError("SHA-256 performance.wav не совпадает с паспортом")
    return approved


take = checked_performance()
story = read("story.json")
with wave.open(str(audio), "rb") as master:
    rate, samples = master.getframerate(), master.getnframes()
    if (
        take["sample_rate"] != rate
        or take["channels"] != master.getnchannels()
        or abs(samples / rate - take["duration"]) > 0.001
    ):
        raise ValueError("Паспорт расходится с WAV")
    # Полную фонограмму округляем вверх до целого кадра, не обрезая хвост.
    frames = (samples * F + rate - 1) // rate

times = take["timings"]
parts = take["parts"]
if [t["line_id"] for t in times] != [r["line_id"] for r in story["lines"]]:
    raise ValueError("Проверьте порядок реплик")
T = {int(r["line_id"][1:]): r for r in times}
P = {(int(r["line_id"][1:]), r["part"] - 1): r for r in parts}
if len(P) != len(parts) or {n for n, _ in P} != set(T):
    raise ValueError("Проверьте состав частей реплик")


def st(n):
    return T[n]["start"]


def end(n):
    return T[n]["end"]


def at(n, i, p=0):
    h = P[n, i]
    return (1 - p) * h["start"] + p * h["end"]


def fr(t):
    return round(t * F)


previous = 0
for n in T:
    if not previous <= st(n) < end(n) <= samples / rate + 0.001:
        raise ValueError(f"Нарушены границы R{n}")
    previous = end(n)
    group = [p for p in parts if p["line_id"] == f"R{n}"]
    if not group or [p["part"] for p in group] != list(range(1, len(group) + 1)):
        raise ValueError(f"Нарушена нумерация частей R{n}")
    cursor = st(n) - 0.001
    for part in group:
        if not cursor <= part["start"] < part["end"] <= end(n) + 0.001:
            raise ValueError(f"Часть R{n} вне границ реплики")
        cursor = part["end"] - 0.001


def drum_timing():
    first = fr(st(32))
    last = fr(end(33) + 0.49)

    def cue(n, i, fraction):
        return round(at(n, i, fraction) - first / F, 6)

    return dict(
        narration_sha256=take["sha256"],
        first_frame=first,
        frames=last - first,
        membrane=cue(32, 0, 0.83),
        quill=cue(32, 1, 0.70),
        start=cue(32, 2, 0.083),
        voice=cue(33, 0, 0.12),
        moving=cue(33, 1, 0.32),
        line=cue(33, 2, 0.60),
        stop=round(cue(33, 2, 1) - 0.25, 6),
    )


def sheet_timing():
    first = fr(st(72) - 0.53)
    last = min(frames, fr(end(74) + 1.58))
    onset = st(73) + take["extra_sheet_offset"]
    if not st(73) <= onset < end(73):
        raise ValueError("Начало слова «ещё» вне R73")
    visible = onset - first / F
    question = st(74) - first / F
    stop = question - min(0.67, (question - visible) * 0.25)
    # Правый край листа пересекает границу кадра на 15,2% движения.
    travel = (stop - visible) / (1 - 0.152)
    if not 0 <= stop - travel < visible < stop < question:
        raise ValueError("Сверьте движение листа с R73 и R74")
    return dict(
        narration_sha256=take["sha256"],
        first=first,
        cut_before=last,
        frames=last - first,
        duration=(last - first) / F,
        travel_from=stop - travel,
        travel_s=travel,
        first_visible=visible,
        rest=stop,
    )


def reuse_stamps(previous_path):
    """Обновить только отметки старого формата после сверки опорных данных."""
    previous_bytes = previous_path.read_bytes()
    old_id = hashlib.sha256(previous_bytes).hexdigest()
    current_id = render_id(take)
    if render_id(json.loads(previous_bytes)) != current_id:
        raise ValueError("Звук или хронометраж изменился. Пересоберите сцены")
    folder = Path(__file__).resolve().parent / "clips"
    migrated = []
    for stamp in folder.glob("*.passport"):
        if stamp.read_text() == old_id:
            stamp.write_text(current_id)
            migrated.append(stamp.stem)
    print("Проверено и обновлено отметок", len(migrated), sorted(migrated))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--reuse", type=Path, help="Прежний паспорт для сверки локальных клипов")
    args = parser.parse_args()
    if args.reuse is not None:
        reuse_stamps(args.reuse)
    print(f"{audio.name} · {take['sha256']} · {samples/rate:.3f} с · {frames} кадров")
    print("A4", drum_timing())
    print("A10", sheet_timing())
