"""Карта визуальных якорей 2.3. Только при приёмке нужен локальный MP4."""
import hashlib
import json
import re
import subprocess

if __package__:
    from .materials import refs
    from .visual import index, read, require, words
else:
    from materials import refs
    from visual import index, read, require, words


def check_anchors(root, story, lines, sources, pair):
    data = read(root / "anchors.json")
    words(data, ("revision", "voice", "sha256"), "Карта якорей")
    require(data["revision"] == story["revision"], "Другая редакция сценария в anchors.json")
    require(re.fullmatch(r"[0-9a-f]{64}", data["sha256"]), "Нужна сумма sha256 файла anchors.mp4")
    for key in ("fps", "width", "height", "frames"):
        require(type(data.get(key)) is int and data[key] > 0, f"Нужно целое положительное {key}")
    require(data["width"] % 2 == data["height"] % 2 == 0, "Нужны чётные размеры кадра")
    fps, frames = data["fps"], data["frames"]
    timings = index(data.get("timings"), "line_id", "R")
    require(list(timings) == list(lines), "Сверьте состав и порядок реплик в timings")
    previous = 0
    for rid, row in timings.items():
        start, end = row.get("start"), row.get("end")
        require(type(start) in (int, float) and type(end) in (int, float)
                and previous <= start < end <= frames / fps + 1e-6,
                f"{rid} · проверьте границы реплики в секундах")
        previous = end

    approved = {d["idea"] for d in pair["resonance"]["decisions"] if d["verdict"] == "try"}
    anchors = index(data.get("anchors"), "id", "A")
    require(anchors, "Нужен хотя бы один якорь")
    previous, expected = 0, []
    for aid, row in anchors.items():
        words(row, "title task status before change hold limit test cue".split(), aid)
        start, end, reveal = row.get("start"), row.get("end"), row.get("reveal")
        require(all(type(n) is int for n in (start, end, reveal))
                and previous <= start <= reveal < end <= frames,
                f"{aid} · проверьте порядок, границы якоря и кадр reveal")
        cue = timings.get(row["cue"])
        require(cue and cue["start"] * fps - 1 - 1e-6 <= reveal <= cue["end"] * fps + 1 + 1e-6,
                f"{aid} · кадр reveal вне реплики cue")
        ids = refs(row, sources, aid)
        require(all(sources[e]["status"] == "verified" for e in ids), f"{aid} · непроверенный источник")
        ideas = row.get("ideas")
        require(isinstance(ideas, list) and all(isinstance(i, str) and i in approved for i in ideas)
                and len(ideas) == len(set(ideas)), f"{aid} · нужны уникальные D с решением try")
        require(ids or ideas, f"{aid} · укажите источник E или идею D")
        guide = row.get("guide")
        require(isinstance(guide, list) and guide and all(type(n) is int and 1 <= n <= 120 for n in guide)
                and len(guide) == len(set(guide)), f"{aid} · проверьте номера приёмов guide (1–120)")
        if previous < start:
            expected.append([previous, start])
        previous = end
    if previous < frames:
        expected.append([previous, frames])
    gaps = data.get("gaps")
    require(expected and gaps == expected and all(type(n) is int for span in gaps for n in span),
            "В gaps нужны все чёрные промежутки между якорями и по краям, минимум один")
    return data


def run(*args):
    try:
        return subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, check=True).stdout
    except FileNotFoundError as exc:
        raise ValueError(f"Для приёмки 2.3 установите {args[0]}") from exc
    except subprocess.CalledProcessError as exc:
        raise ValueError(f"{args[0]} не смог прочесть anchors.mp4 · "
                         + exc.stderr.decode(errors="replace").strip()[:400]) from exc


def check_samples(path, data):
    # Один проход декодирования. В память попадают только середины интервалов.
    samples = {(a + b) // 2: False for a, b in data["gaps"]}
    samples.update({(row["start"] + row["end"]) // 2: True for row in data["anchors"]})
    select = "+".join(f"eq(n,{n})" for n in sorted(samples))
    pixels = run("ffmpeg", "-v", "error", "-xerror", "-protocol_whitelist", "file", "-i", path,
                 "-map", "0:v:0", "-vf", f"select='{select}',scale=160:90:flags=area,format=gray",
                 "-fps_mode", "passthrough", "-f", "rawvideo", "pipe:1")
    size = 160 * 90
    require(len(pixels) == len(samples) * size, "Не удалось получить все контрольные кадры")
    for i, frame in enumerate(sorted(samples)):
        visible = max(pixels[i*size:(i+1)*size]) > 8
        expected = "изображение" if samples[frame] else "чёрный промежуток"
        require(visible == samples[frame], f"Кадр {frame} · ожидалось {expected}")


def check_video(root):
    """Сверка локальной пробы с уже проверенной картой перед подписью 2.3."""
    path = root / "anchors.mp4"
    require(path.is_file(), "Для приёмки 2.3 нужен локальный anchors.mp4")
    data = read(root / "anchors.json")
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    require(digest.hexdigest() == data["sha256"], "Сумма sha256 не совпадает с anchors.mp4")

    info = json.loads(run("ffprobe", "-v", "error", "-protocol_whitelist", "file", "-of", "json",
                          "-show_streams", "-show_format", path))
    streams = info.get("streams", [])
    video = [s for s in streams if s["codec_type"] == "video"]
    audio = [s for s in streams if s["codec_type"] == "audio"]
    require("mp4" in info["format"]["format_name"].split(",")
            and len(video) == len(audio) == 1 and video[0]["codec_name"] == "h264"
            and audio[0]["codec_name"] == "aac", "Нужен MP4 с одной дорожкой H.264 и одной AAC")
    v, a = video[0], audio[0]
    require((v["width"], v["height"]) == (data["width"], data["height"]), "Не совпадает размер кадра")
    fps = data["fps"]
    require(v["avg_frame_rate"] == v["r_frame_rate"] == f"{fps}/1", "Не совпадает частота кадров fps")
    duration = data["frames"] / fps
    require(v.get("nb_frames") == str(data["frames"]) and abs(float(v["duration"]) - duration) <= 1e-6,
            "Не совпадает число кадров или длительность видео")
    require(abs(float(a["duration"]) - duration) <= 1 / fps + 1e-6
            and abs(float(info["format"]["duration"]) - duration) <= 1 / fps + 1e-6,
            "Длительность звука или MP4 расходится с картой больше чем на кадр")
    check_samples(path, data)
