"""2.2.1–2.2.2. Партитура, исходная речь, разбор интонаций и монтаж пауз."""
import hashlib
import math
import re
import wave

if __package__:
    from .visual import index, read, require, sha, words
else:
    from visual import index, read, require, sha, words


TAG = re.compile(r"\[[A-Za-z]+(?:[ '-][A-Za-z]+)*\]")


def tokens(text):
    # Оставляем буквенный состав. Ударение и пунктуация могут отличаться.
    return re.findall(r"\w+", text.casefold().replace("\u0301", "").replace("ё", "е"))


def check_score(root, story, lines):
    path = root / "score.json"
    data = read(path)
    words(data, ["model", "voice"], "Партитура")
    require(data.get("revision") == story["revision"], "Другая редакция в score.json")
    require("elevenlabs" in data["model"].casefold(), "Для партитуры нужна модель ElevenLabs")
    score = index(data.get("lines"), "line_id", "R")
    require(list(score) == list(lines), "Сверьте состав и порядок реплик в score.json")
    for rid, row in score.items():
        words(row, ["text", "direction"], rid)
        text = TAG.sub(" ", row["text"])
        require("[" not in text and "]" not in text, f"{rid} · проверьте тег в квадратных скобках")
        require(tokens(text) == tokens(lines[rid]["text"]), f"{rid} · в партитуре изменены слова")
    return sha(path.read_bytes())


def check_narration(root, story, lines):
    score_hash = check_score(root, story, lines)
    take = read(root / "narration.json")
    check_map(take, story["revision"], score_hash, lines, "narration")
    return take


def check_map(take, revision, score_hash, lines, name):
    words(take, ["sha256", "listening"], "Проверка озвучки")
    require(take.get("revision") == revision, f"Другая редакция в {name}.json")
    require(take.get("score_sha256") == score_hash, "Обновилась партитура. Проверьте озвучку")
    require(re.fullmatch(r"[0-9a-f]{64}", take["sha256"]), f"Нужна сумма sha256 файла {name}.wav")
    duration = take.get("duration")
    require(type(duration) in (int, float) and 0 < duration < math.inf, "Проверьте длительность мастера")
    require(type(take.get("sample_rate")) is int and take["sample_rate"] in (44100, 48000),
            "Нужен мастер 44100 или 48000 Гц")
    require(type(take.get("channels")) is int and take["channels"] in (1, 2), "Нужно моно или стерео")
    timings = index(take.get("timings"), "line_id", "R")
    require(list(timings) == list(lines), f"Сверьте состав и порядок реплик в {name}.json")
    previous = 0
    for rid, row in timings.items():
        start, end = row.get("start"), row.get("end")
        require(type(start) in (float, int) and type(end) in (float, int)
                and previous <= start < end <= duration + 1e-6,
                f"{rid} · проверьте границы реплики в {name}.json")
        previous = end
    # Одну реплику можно произнести несколькими фразами. Проверяем непрерывную
    # нумерацию внутри строки и внешние границы, оставляя место для пауз.
    parts = take.get("parts")
    require(isinstance(parts, list) and parts, f"Добавьте части реплик в {name}.json")
    i = 0
    for rid, row in timings.items():
        first = i
        last = row["start"]
        while i < len(parts) and isinstance(parts[i], dict) and parts[i].get("line_id") == rid:
            start, end = parts[i].get("start"), parts[i].get("end")
            number = parts[i].get("part")
            require(type(number) is int and number == i-first+1 and type(start) in (float, int)
                    and type(end) in (float, int) and last <= start < end <= row["end"],
                    f"{rid} · проверьте порядок и границы частей в {name}.json")
            last = end
            i += 1
        require(first < i and parts[first]["start"] == row["start"] and last == row["end"],
                f"{rid} · части не покрывают реплику в {name}.json")
    require(i == len(parts), f"Лишние части в {name}.json")


def needs_retake(root):
    """Отказ критика относится только к прослушанному исходному WAV."""
    try:
        review = read(root / "performance.json")
    except (OSError, ValueError):
        # Незавершённый отчёт сам по себе не отменяет сдачу диктора.
        return False
    return (review.get("verdict_after") == "retake"
            and review.get("source_sha256") == read(root / "narration.json")["sha256"])


def gaps(take):
    """Интервалы по разметке в секундах, включая хвост последней части."""
    parts = take["parts"]
    result = {}
    for i, part in enumerate(parts):
        stop = parts[i+1]["start"] if i+1 < len(parts) else take["duration"]
        result[(part["line_id"], part["part"])] = stop - part["end"]
    return result


def check_performance(root, source):
    review = read(root / "performance.json")
    require(review.get("source_sha256") == source["sha256"], "Критик слушал другой дубль. Повторите 2.2.2")
    require(review.get("verdict_before") in ("pass", "revise", "retake"), "Нужен вердикт до правок")
    require(review.get("verdict_after") != "retake", "Критик запросил новый дубль на 2.2.1")
    require(review.get("verdict_after") == "pass", "Вердикт после прослушивания должен быть pass")
    lines = [row["line_id"] for row in source["timings"]]
    check_map(review, source["revision"], source["score_sha256"], lines, "performance")
    notes = review.get("critique")
    require(isinstance(notes, list) and notes, "Нужны наблюдения критика об интонации")
    for note in notes:
        words(note, ["line_id", "before", "action", "after"], "Разбор интонации")
        require(note["line_id"] in lines, "В разборе интонации нет такой реплики")

    before, after = gaps(source), gaps(review)
    require(list(before) == list(after), "После монтажа изменился состав частей реплик")
    pauses = review.get("pauses")
    require(isinstance(pauses, list), "Нужна карта пауз, включая пустую")
    seen = set()
    tolerance = .005 + 1e-9
    for row in pauses:
        words(row, ["line_id", "reason"], "Обоснование паузы")
        key = (row["line_id"], row.get("part"))
        require(type(key[1]) is int and key in before and key not in seen, "Неверный адрес или повтор паузы")
        for label, values in (("before", before), ("after", after)):
            value = row.get(label)
            require(type(value) in (int, float) and value >= 0 and abs(value - values[key]) <= tolerance,
                    f"{key[0]}.{key[1]} · длительность паузы {label} расходится с разметкой")
        seen.add(key)
    for key in before:
        require(after[key] - before[key] <= tolerance or key in seen,
                f"{key[0]}.{key[1]} · объясните добавленную паузу")
    if not pauses or source["sha256"] == review["sha256"]:
        words(review, ["unchanged_reason"], "Почему не нужны правки")
    if source["sha256"] == review["sha256"]:
        unchanged = ("timings", "parts", "duration", "sample_rate", "channels")
        require(review["verdict_before"] == "pass" and not pauses
                and all(review[key] == source[key] for key in unchanged),
                "Для неизменённой фонограммы нужны исходные границы, pass и пустая карта пауз")
    return review


def check_sync(anchors, take):
    require(anchors.get("narration_sha256") == take["sha256"], "Ролик ссылается на другой мастер")
    require(anchors["timings"] == take["timings"], "Перенесите точные timings из performance.json")
    require(abs(anchors["frames"] - anchors["fps"] * take["duration"]) <= 1 + 1e-6,
            "Длительность ролика расходится с мастер-файлом больше чем на кадр")


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as src:
        for chunk in iter(lambda: src.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def check_audio(root, name="narration"):
    """Приёмка локального PCM после проверки карты. Не заменяет прослушивание."""
    path = root / f"{name}.wav"
    require(path.is_file(), f"Для приёмки нужен локальный {path.name}")
    take = read(root / f"{name}.json")
    require(digest(path) == take["sha256"], f"Сумма sha256 не совпадает с {path.name}")
    try:
        with wave.open(str(path), "rb") as master:
            rate, length = master.getframerate(), master.getnframes()
            require(master.getsampwidth() in (2, 3, 4), "Нужен PCM 16, 24 или 32 бит")
            require(rate == take["sample_rate"] and master.getnchannels() == take["channels"],
                    "Сверьте число каналов и частоту WAV с narration.json")
            require(abs(length / rate - take["duration"]) <= .001, "Длительность WAV изменилась")
            width = master.getsampwidth() * master.getnchannels()
            master.setpos(length - 1)
            require(len(master.readframes(1)) == width, f"Конец {path.name} обрезан")
            for row in take["parts"]:
                start = round(row["start"] * rate)
                pending = min(round(row["end"] * rate), length) - start
                master.setpos(start)
                while pending > 0:
                    block = min(pending, rate)
                    if master.readframes(block).strip(b"\0"):
                        break
                    pending -= block
                else:
                    raise ValueError(f'{row["line_id"]} · интервал WAV полностью пуст')
    except (wave.Error, EOFError) as exc:
        raise ValueError(f"Проверьте формат {path.name}, нужен PCM") from exc
