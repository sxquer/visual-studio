#!/usr/bin/env python3
"""Пакет препродакшена. Только локальная проверка и представление решений агентов."""
import argparse
import base64
import csv
import hashlib
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree

KINDS = dict(memory="Память", reconstruction="Реконструкция", diagram="Схема",
             archive="Архивная заявка", observation="Наблюдение", pause="Пауза")
SHOT = "id beat lines kind image intent change transition sound sources avoid".split()
SOURCE = "id title url locator supports limits status rights".split()
HERE = Path(__file__).resolve().parent


def require(ok, why):
    if not ok:
        raise ValueError(why)


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf8")


def read(path):
    data = json.loads(path.read_text(encoding="utf8"))
    require(isinstance(data, dict), f"{path.name} должен содержать объект")
    return data


def sha(data):
    return hashlib.sha256(data).hexdigest()


def words(obj, keys, context):
    require(isinstance(obj, dict), f"{context} — нужен объект")
    for key in keys:
        require(isinstance(obj.get(key), str) and obj[key].strip(), f"{context} — заполните {key}")


def index(items, key, prefix):
    require(isinstance(items, list), f"Ожидался список {key}")
    result = {}
    for item in items:
        words(item, [key], key)
        code = item[key]
        require(re.fullmatch(prefix + r"[0-9]+", code) and code not in result,
                f"Повторный или неверный ID {code}")
        result[code] = item
    return result


def check_story(story):
    words(story, ["title", "revision"], "Сценарий")
    scenes = index(story["scenes"], "scene_id", "B")
    lines = index(story["lines"], "line_id", "R")
    require(scenes and lines, "Нет сцен или строк")
    expected = []
    for bid, beat in scenes.items():
        ids = beat["line_ids"]
        require(isinstance(ids, list) and ids, f"{bid} без строк")
        for rid in ids:
            require(rid in lines and lines[rid]["scene_id"] == bid, f"{bid} ссылается на чужую строку")
            words(lines[rid], ["text"], rid)
        expected.extend(ids)
    require(expected == list(lines), "Порядок строк в сценах расходится с текстом")
    return scenes, lines


def plain(path, title):
    raw = path.read_bytes()
    text = raw.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    scenes, lines = [], []
    for block in re.split(r"\n\s*\n", text.strip()):
        if not block.strip():
            continue
        bid = f"B{len(scenes)+1}"
        ids = []
        for row in block.splitlines():
            rid = f"R{len(lines)+1}"
            ids.append(rid)
            lines.append(dict(line_id=rid, scene_id=bid, text=row))
        scenes.append(dict(scene_id=bid, line_ids=ids))
    return dict(title=title or path.stem, revision=sha(raw)[:16], timing="unmeasured",
                scenes=scenes, lines=lines, loops=[])


def init(path, root, title=None):
    require(not root.exists(), "Выберите новый каталог. Исходные проекты не перезаписываются")
    handoff = path.suffix.lower() == ".json"
    story = read(path) if handoff else plain(path, title)
    scenes, _ = check_story(story)
    (root / "frames").mkdir(parents=True)
    if handoff:
        (root / "story.json").write_bytes(path.read_bytes())
    else:
        save(root / "story.json", story)
        (root / "original.txt").write_bytes(path.read_bytes())
    ref = dict(revision=story["revision"], story_sha256=sha((root / "story.json").read_bytes()))
    save(root / "stages.json", dict(workflow=4, accepted=[]))
    save(root / "evidence.json", {**ref, "sources": [], "reviews": []})
    (root / "concept.md").write_text("", encoding="utf8")
    rows = []
    for n, (bid, beat) in enumerate(scenes.items(), 1):
        shot = dict.fromkeys(SHOT, "")
        shot.update(id=f"S{n:02}", beat=bid, lines=beat["line_ids"], sources=[])
        rows.append(shot)
    save(root / "plan.json", {**ref, "concept": "", "shots": rows})
    print(f'{story["revision"]} · {len(rows)} сцен. Начните с досье 2.1 в evidence.json')


def get_frames(root, shots, folder="frames"):
    images = {}
    require((root / folder).is_dir(), f"Нет каталога {folder}")
    for path in sorted((root / folder).iterdir()):
        if path.name.startswith("."):
            continue
        require(path.stem in shots and path.suffix == ".svg" and not path.is_symlink(),
                f"Эскиз без плана или неверный формат {path.name}")
        data = path.read_bytes()
        require(len(data) < 2_000_000 and b"<!" not in data and b"<?" not in data,
                f"Нужен статический SVG до 2 МБ {path.name}")
        svg = ElementTree.fromstring(data)
        require(svg.tag == "{http://www.w3.org/2000/svg}svg" and "viewBox" in svg.attrib,
                f"Неверный SVG {path.name}")
        for node in svg.iter():
            tag = node.tag.split("}")[-1]
            require(tag in "svg g path rect line circle ellipse polyline polygon defs linearGradient radialGradient stop clipPath pattern text tspan".split(),
                    f"Лишний элемент {tag} в {path.name}")
            for key, val in node.attrib.items():
                require(not key.split("}")[-1].lower().startswith("on")
                        and key not in ("style", "href") and "}" not in key
                        and not re.search(r"(?i)url\s*\((?!#)|javascript:|https?:|data:|//", val),
                        f"Лишняя ссылка или стиль {path.name}")
        images[path.stem] = "data:image/svg+xml;base64," + base64.b64encode(data).decode()
    ordered = {sid: images[sid] for sid in shots if sid in images}
    require(ordered, "Нужен хотя бы один режиссёрский эскиз frames/S01.svg или другого плана")
    return ordered


def inscriptions(frames, steps):
    result = {}
    for key, uri in {**frames, **steps}.items():
        svg = ElementTree.fromstring(base64.b64decode(uri.split(",", 1)[1]))
        labels = [" ".join("".join(t.itertext()).split()) for t in svg.iter("{http://www.w3.org/2000/svg}text")]
        if labels:
            result[key] = list(dict.fromkeys(labels))
    return result


def check_lettering(root, frames, steps, lines):
    def normalized(text):
        return " ".join(re.findall(r"\w+", text.casefold()))
    spoken = {normalized(row["text"]) for row in lines.values()} - {""}
    actual = inscriptions(frames, steps)
    path = root / "lettering.json"
    ledger = read(path) if path.exists() else {}
    require(actual.keys() == ledger.keys(), "Нужны основания для каждой надписи в lettering.json")
    for key, labels in actual.items():
        record = ledger[key]
        words(record, ["purpose", "loss"], key)
        require(record["text"] == labels, f"Изменились надписи {key}")
        require(record["purpose"] in {"orientation","comparison","evidence","prop","exception"},
                f"Неизвестная функция текста {key}")
        if any(normalized(label) in spoken for label in labels):
            require(record["purpose"] == "exception", f"Повтор реплики в кадре {key}. Уберите или объясните исключение")
        if record["purpose"] == "exception":
            words(record, ["why_cc_insufficient"], key)
    return ledger


def anchor_tools():
    if __package__:
        from . import anchors
    else:
        import anchors
    return anchors


def narration_tools():
    if __package__:
        from . import narration
    else:
        import narration
    return narration


def score(root):
    require(pipeline(root) is STAGES, "Партитура доступна в workflow 4")
    require(len(current(root)) >= 2, "Сначала примите 2.1 и 2.2")
    load(root, 2)
    story = read(root / "story.json")
    return narration_tools().check_score(root, story, check_story(story)[1])


def load(root, stop=None):
    stages = pipeline(root)
    board = board_stage(stages)
    if stop is None:
        stop = board
    require(1 <= stop <= len(stages), "Неизвестный этап")
    target = stages[stop-1][0]
    story = read(root / "story.json")
    scenes, lines = check_story(story)
    evidence = read(root / "evidence.json")

    def same_revision(data):
        require(data["revision"] == story["revision"]
                and data["story_sha256"] == sha((root / "story.json").read_bytes()),
                "Другая редакция сценария. Повторите сверку источников и плана")

    same_revision(evidence)
    if (root / "original.txt").exists():
        require(story == plain(root / "original.txt", story["title"]), "Изменён исходный текст")
    sources = index(evidence["sources"], "id", "E")
    for eid, entry in sources.items():
        words(entry, SOURCE, eid)
        u = urlsplit(entry["url"])
        require(u.scheme in ["https", "http"] and u.hostname and not u.username and not u.password,
                f"Неверная ссылка {eid}")
        require(entry["status"] in ("lead", "verified") and
                entry["rights"] in ("unknown", "reference_only", "cleared"), f"Статус {eid}")
        if entry["rights"] == "cleared":
            words(entry, ["permission"], eid)
    pair = {}
    if stages is not LEGACY_STAGES:
        if __package__:
            from . import materials
        else:
            import materials
        materials.check_archive(evidence, lines, sources)
        if target != "archivist":
            pair = materials.check_pair(root, story, lines, sources)
    if target in ("archivist", "material_director"):
        return
    anchor_data = {}
    if stages is STAGES:
        anchor_data["narration"] = narration_tools().check_narration(root, story, lines)
        if target == "narration_director":
            return
        anchor_data["performance"] = narration_tools().check_performance(root, anchor_data["narration"])
        if target == "intonation_critic":
            return
    if stages is STAGES or stages is V3_STAGES:
        anchor_data["anchors"] = anchor_tools().check_anchors(root, story, lines, sources, pair)
        if stages is STAGES:
            narration_tools().check_sync(anchor_data["anchors"], anchor_data["performance"])
        if target == "anchor_director":
            return
    beats = read(root / "beats.json")["beats"]
    require(list(index(beats, "id", "B")) == list(scenes), "Проверьте порядок сцен в beats")
    for row in beats:
        words(row, ["before", "event", "pull", "withhold", "test"], row["id"])
    if pair:
        materials.check_choices(beats, pair)
    if target == "silent_dramaturg":
        return
    treatment = (root / "concept.md").read_text(encoding="utf8").strip()
    require(treatment, "Пустая концепция")
    if target == "visual_author":
        return
    plan = read(root / "plan.json")
    same_revision(plan)
    words(plan, ["concept"], "План")
    shots = index(plan["shots"], "id", "S")
    spans = []
    for sid, item in shots.items():
        require(set(item) == set(SHOT), f"Проверьте поля плана {sid}. Таймкоды хранятся отдельно")
        words(item, set(SHOT) - {"sources", "lines"}, sid)
        bid = item["beat"]
        require(bid in scenes and item["kind"] in KINDS, f"Неизвестная сцена или тип {sid}")
        require(isinstance(item["lines"], list) and item["lines"], f"Пустой план {sid}")
        require(all(r in lines and lines[r]["scene_id"] == bid for r in item["lines"]),
                f"{sid} пересекает границу сцены или содержит неизвестную строку")
        spans += item["lines"]
        refs = item["sources"]
        require(isinstance(refs, list) and all(e in sources for e in refs), f"Неизвестный источник {sid}")
        if item["kind"] in ("archive", "diagram", "reconstruction"):
            require(any(sources[e]["status"] == "verified" for e in refs),
                    f"{sid} требует проверенного источника")
    require(spans == list(lines), "Пропуск, перестановка или повтор реплики")
    if target == "shot_director":
        return
    silent = read(root / "silent.json")["shots"]
    require(list(index(silent, "id", "S")) == list(shots), "Сверьте порядок немой версии")
    for row in silent:
        words(row, ["question", "visible"], row["id"])
        if "cue_at" in row:
            require(row["cue_at"] in shots[row["id"]]["lines"], f'Ранняя звуковая помета {row["id"]}')
        require(isinstance(row["cue"], str) and len(row["cue"]) <= 72, f'Длинная помета {row["id"]}')
    if target == "access_editor":
        return
    frames = get_frames(root, shots)
    require(list(frames) == list(shots), "В немой версии нужны эскизы всех планов")
    steps = get_frames(root, lines, "steps") if (root / "steps").is_dir() else {}
    lettering = check_lettering(root, frames, steps, lines)
    if stop > board:
        review = read(root / "review.json")
        words(review, ["method", "retelling", "result", "limits"], "Независимая проверка")
        require(review["sample"] == snapshot(root, board), "Зритель видел предыдущую версию")
        require(review["result"] in ("revise", "pass"), "Опишите результат проверки")
        require(isinstance(review["findings"], list), "Нужны наблюдения")
        for note in review["findings"]:
            words(note, ["shot", "observation", "action"], "Наблюдение")
            require(note["shot"] in shots and stage_number(stages, str(note["return_to"])) <= board,
                    "Куда вернуть замечание?")
    if target == "production_editor":
        require(review["result"] == "pass", "Сначала устраните сбой, затем новое независимое чтение")
        require((root / "handover.md").read_text(encoding="utf8").strip(), "Нет заявки продакшену")
    return dict(story=story, plan=plan, treatment=treatment, evidence=evidence, beats=beats, lettering=lettering,
                silent=silent, frames=frames, steps=steps, labels=KINDS, **pair, **anchor_data)


STAGES = [
    ("archivist", ["story.json", "original.txt", "evidence.json"]),
    ("material_director", ["resonance.json", "derivatives.json"]),
    ("narration_director", ["score.json", "narration.json"]),
    ("intonation_critic", ["performance.json"]),
    ("anchor_director", ["anchors.json"]),
    ("silent_dramaturg", ["beats.json"]),
    ("visual_author", ["concept.md"]),
    ("shot_director", ["plan.json"]),
    ("access_editor", ["silent.json"]),
    ("board_artist", ["frames/*.svg", "steps/*.svg", "lettering.json"]),
    ("first_viewer", ["review.json"]),
    ("production_editor", ["handover.md"]),
]
MEDIA = {"narration_director": "narration.wav", "intonation_critic": "performance.wav",
         "anchor_director": "anchors.mp4"}
V3_STAGES = [step for step in STAGES if step[0] not in ("narration_director", "intonation_critic")]
V2_STAGES = [step for step in V3_STAGES if step[0] != "anchor_director"]
LEGACY_STAGES = [step for step in V2_STAGES if step[0] != "material_director"]
WORKFLOWS = {1: LEGACY_STAGES, 2: V2_STAGES, 3: V3_STAGES, 4: STAGES}


def pipeline(root):
    # Только существующий журнал может задать прежний порядок этапов.
    journal = root / "stages.json"
    if journal.is_file():
        log = read(journal)
        if "workflow" not in log and log["accepted"]:
            return LEGACY_STAGES
        version = log.get("workflow", 4)
        require(type(version) is int and version in WORKFLOWS, "Неизвестная версия порядка этапов")
        return WORKFLOWS[version]
    return STAGES


def label(stages, n):
    if stages is STAGES and n >= 3:
        return f"2.2.{n-2}" if n <= 4 else f"2.{n-2}"
    return str(n) if stages is LEGACY_STAGES else f"2.{n}"


def participants(stages, agent):
    if stages is not LEGACY_STAGES:
        if agent == "archivist":
            return "archivist + document_researcher, object_researcher, witness_researcher"
        if agent == "material_director":
            return "material_director + resonance_editor"
    return agent


def board_stage(stages):
    return next(i for i, (agent, _) in enumerate(stages, 1) if agent == "board_artist")


def stage_number(stages, value):
    if value is None:
        return board_stage(stages)
    # Числовые ссылки в прежних заметках по-прежнему адресуют основные этапы.
    if stages is not LEGACY_STAGES and value.isdigit():
        value = f"2.{value}"
    for n in range(1, len(stages)+1):
        if value == label(stages, n):
            return n
    raise ValueError(f"Неизвестный этап {value}. См. status")


def snapshot(root, n):
    # Отпечаток всего пути, включая уже переданные работы.
    stages = pipeline(root)
    board = board_stage(stages)
    seq = [(p.relative_to(root).as_posix(), sha(p.read_bytes()))
           for _, patterns in stages[:n] for pattern in patterns for p in sorted(root.glob(pattern))]
    if n >= board:
        seq.append(("view.html", sha((HERE / "view.html").read_bytes())))
        cards = reader(load(root, board))["cards"]
        seq.append(("captions", sha(json.dumps(cards, ensure_ascii=False).encode())))
    return sha(json.dumps(seq, ensure_ascii=False).encode())


def current(root):
    stages = pipeline(root)
    records = read(root / "stages.json")["accepted"] if (root / "stages.json").is_file() else []
    valid = []
    for n, rec in enumerate(records, 1):
        if n > len(stages) or rec.get("agent") != stages[n-1][0]:
            break
        try:
            observed = snapshot(root, n)
            # Архив без локального мастера переносим. Подмена имеющегося файла
            # отменяет подпись этого этапа и все зависящие от него решения.
            if stages is STAGES and rec["agent"] in MEDIA:
                media = root / MEDIA[rec["agent"]]
                if media.exists() and narration_tools().digest(media) != read(media.with_suffix(".json"))["sha256"]:
                    break
                if rec["agent"] == "narration_director" and narration_tools().needs_retake(root):
                    break
        except (ValueError, TypeError, OSError, KeyError, ElementTree.ParseError):
            break
        if rec.get("snapshot") != observed:
            break
        valid.append(rec)
    return valid


def accept(root, n, note):
    stages = pipeline(root)
    valid = current(root)
    require(1 <= n <= len(stages) and n <= len(valid)+1, "Сначала завершите предыдущий этап")
    require(note.strip(), "Нужно основание для передачи")
    load(root, n)
    agent = stages[n-1][0]
    if agent in ("narration_director", "intonation_critic"):
        require(not narration_tools().needs_retake(root), "Критик запросил новый дубль на 2.2.1")
        narration_tools().check_audio(root)
        if agent == "intonation_critic":
            narration_tools().check_audio(root, "performance")
    if agent == "anchor_director":
        # Видео смотрят локально при приёмке. Подпись должна переноситься без него.
        anchor_tools().check_video(root)
    record = dict(agent=agent, note=note, snapshot=snapshot(root, n))
    version = next(v for v, path in WORKFLOWS.items() if path is stages)
    log = {} if stages is LEGACY_STAGES else {"workflow": version}
    save(root / "stages.json", {**log, "accepted": valid[:n-1]+[record]})
    print(f'{label(stages, n)} · {record["agent"]} · {record["snapshot"][:12]}')


def chunks(text, width=37):
    """Сначала законченная фраза. Для длинных фраз выбираем группы по смысловым границам."""
    weak = set("в на у к с о со а и но как от из по для из-за что за над под не бы во это так он она её его вы мы я ты".split())
    for sentence in re.split(r"(?<=[!?….])\s+", text.strip()):
        words = sentence.split()
        n = len(words)
        best = {n: (0, [])}
        for i in reversed(range(n)):
            options = []
            for j in range(i+1, n+1):
                part = " ".join(words[i:j])
                if len(part) > 2*width+1 and j > i+1:
                    break
                layouts = []
                if len(part) <= width or j == i+1:
                    layouts.append((0, part))
                for k in range(i+1, j):
                    a, b = " ".join(words[i:k]), " ".join(words[k:j])
                    if max(len(a),len(b)) <= width:
                        cost = abs(len(a)-len(b))*.24 + (9 if words[k-1].lower() in weak else 0)
                        layouts.append((cost, a+"\n"+b))
                if not layouts:
                    continue
                layout, caption = min(layouts)
                boundary = 0 if j == n else 26
                if words[j-1].endswith((",", "—")):
                    boundary = 0
                if words[j-1].lower() in weak:
                    boundary += 30
                penalty = (max(0, 23-len(part)))**2 * .24
                score, rest = best[j]
                options.append((score + layout + 45 + boundary + penalty, [caption] + rest))
            best[i] = min(options)
        yield from best[0][1]


def reader(data):
    lines = {row["line_id"]: row["text"] for row in data["story"]["lines"]}
    cards, imgs, ids = [], [], {}
    for n, (shot, extra) in enumerate(zip(data["plan"]["shots"], data["silent"])):
        for rid in shot["lines"]:
            picture = data["steps"].get(rid, data["frames"][shot["id"]])
            if picture not in ids:
                ids[picture] = len(imgs)
                imgs.append(picture)
            for k, caption in enumerate(chunks(lines[rid])):
                cards.append(dict(frame=ids[picture], shot=n, caption=caption,
                                  cue=extra["cue"] if k == 0 and rid == extra.get("cue_at", shot["lines"][0]) else ""))
    return dict(cards=cards, images=imgs)


def render(name, data):
    safe = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    return (HERE / name).read_text(encoding="utf8").replace("%%DATA%%", safe)


def build(root, out, final=False):
    stages = pipeline(root)
    board = board_stage(stages)
    depth = len(stages) if final else board
    require(len(current(root)) >= depth, f"Не завершены этапы {label(stages, 1)}–{label(stages, depth)}")
    data = load(root, depth)
    require(out.resolve() != root.resolve(), "Укажите отдельную папку для сборки")
    out.mkdir(parents=True, exist_ok=True)
    (out / "view.html").write_text(render("view.html", reader(data)), encoding="utf8")
    (out / "index.html").write_text(render("desk.html", data), encoding="utf8")
    print(f'{len(data["frames"])} планов · отпечаток для проверки {snapshot(root, board)}')
    if final:
        save(out / "package.json", {**data, "review": read(root / "review.json"),
                                    "handover": (root / "handover.md").read_text(encoding="utf8")})
        with (out / "shots.csv").open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(SHOT)
            for shot in data["plan"]["shots"]:
                writer.writerow([cell(shot[key]) for key in SHOT])


def cell(value):
    s = " ".join(value) if isinstance(value, list) else value
    return "'" + s if s.lstrip().startswith(("=", "-", "+", "@")) else s


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmds = parser.add_subparsers(dest="command", required=True)
    for name in ("init", "status", "score", "check", "accept", "preview", "pack"):
        sub = cmds.add_parser(name)
        if name == "init":
            sub.add_argument("input", type=Path)
            sub.add_argument("--title")
        sub.add_argument("root", type=Path)
        if name == "score":
            sub.add_argument("--text", action="store_true", help="Вывести только речь с тегами после проверки")
        if name in ("accept", "check"):
            sub.add_argument("stage", nargs="?" if name == "check" else None,
                             help="2.1–2.10 или 1–10. В workflow 4 также 2.2.1 и 2.2.2 для озвучки")
        if name == "accept":
            sub.add_argument("--note", required=True)
        if name in ("preview", "pack"):
            sub.add_argument("out", type=Path)
    a = parser.parse_args()
    if a.command in ("check", "accept", "status"):
        stages = pipeline(a.root)
        if a.command != "status":
            a.stage = stage_number(stages, a.stage)
    if a.command == "init":
        init(a.input, a.root, a.title)
    elif a.command == "score":
        digest = score(a.root)
        if a.text:
            rows = read(a.root / "score.json")["lines"]
            print("\n\n".join(row["text"] for row in rows), end="")
        else:
            print("score_sha256", digest)
    elif a.command == "status":
        valid = current(a.root)
        for i, (agent, _) in enumerate(stages):
            print(label(stages, i+1), participants(stages, agent), valid[i]["note"] if i < len(valid) else "←" if i == len(valid) else "·")
    elif a.command == "check":
        load(a.root, a.stage)
        print(f"Проверка до этапа {label(stages, a.stage)} пройдена")
    elif a.command == "accept":
        accept(a.root, a.stage, a.note)
    else:
        build(a.root, a.out, a.command == "pack")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, TypeError, OSError, KeyError, ElementTree.ParseError) as exc:
        sys.exit(f"Проверка остановлена · {exc}")
