"""Собрать локальную пробу более длинных пауз без изменения темпа голоса."""
import argparse
import json
import math
import wave
from pathlib import Path

if __package__:
    from .narration import check_audio, digest, gaps
    from .visual import load, pipeline, read, stage_number
else:
    from narration import check_audio, digest, gaps
    from visual import load, pipeline, read, stage_number


def edit(source, pcm, changes, output):
    """Вставка цифровой тишины на самом тихом участке уже существующей паузы."""
    available = gaps(source)
    rate = source["sample_rate"]
    parts = [dict(p) for p in source["parts"]]
    requested = {}
    for edit in changes:
        key = (edit["line_id"], edit["part"])
        length = edit["after"]
        if key not in available or key in requested or not edit.get("reason", "").strip():
            raise ValueError(f"Повтор, неизвестный адрес или нет обоснования {key}")
        if not math.isfinite(length) or length <= available[key]:
            raise ValueError(f"Укажите новую полную длину паузы после {key}")
        requested[key] = dict(edit, before=available[key])
    if not requested:
        raise ValueError("Нет правок для пробного монтажа")
    cuts = []
    with wave.open(str(pcm), "rb") as src:
        size = src.getsampwidth()
        width = size * src.getnchannels()
        offset = 0
        for part in parts:
            key = part["line_id"], part["part"]
            end = part["end"]
            for field in ("start", "end"):
                part[field] = round(part[field] + offset / rate, 7)
            if key not in requested:
                continue
            amount = round(rate * (requested[key]["after"] - available[key]))
            if amount < 1:
                raise ValueError("Длина изменения меньше одного отсчёта")
            start = round(rate * end)
            gap = round(rate * available[key])
            window = round(.012 * rate)
            src.setpos(start)
            raw = src.readframes(gap)
            # Пригодный участок должен быть тихим на обоих каналах.
            def peak(k):
                return max(abs(int.from_bytes(raw[i:i+size], "little", signed=True))
                           for i in range(k*width, (k+window)*width, size))

            choices = [(peak(k), k) for k in range(window, gap-2*window, window//2)]
            if not choices or min(choices)[0] > (1 << (8*size-1)) * .001:
                raise ValueError(f"{key} · нет тихого стыка. Проверьте вдох и границы вручную")
            cuts.append((start + min(choices)[1] + window//2, amount))
            offset += amount
        if output.exists():
            raise FileExistsError(output)
        with wave.open(str(output), "wb") as dst:
            dst.setparams(src.getparams())
            src.rewind()
            for cut, count in cuts:
                dst.writeframesraw(src.readframes(cut-src.tell()))
                while count:
                    block = min(rate, count)
                    dst.writeframesraw(bytes(width*block))
                    count -= block
            dst.writeframesraw(src.readframes(src.getnframes()-src.tell()))
        duration = (src.getnframes()+offset)/rate
    timings = []
    for row in source["timings"]:
        spans = [p for p in parts if p["line_id"] == row["line_id"]]
        timings.append(dict(row, start=spans[0]["start"], end=spans[-1]["end"]))
    return dict(source, parts=parts, timings=timings, duration=duration, pauses=list(requested.values()),
                source_sha256=source["sha256"], sha256=digest(output),
                listening="", verdict_before="revise", verdict_after=None, critique=[])


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("plan", type=Path)
    cli.add_argument("out", type=Path)
    args = cli.parse_args()
    load(args.root, stage_number(pipeline(args.root), "2.2.1"))
    check_audio(args.root)
    args.out.mkdir(parents=True, exist_ok=False)
    data = edit(read(args.root / "narration.json"), args.root / "narration.wav",
                json.loads(args.plan.read_text(encoding="utf-8")), args.out / "performance.wav")
    (args.out / "performance.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2)+"\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
