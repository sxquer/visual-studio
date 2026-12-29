"""Контроль связей в досье и парной разработке. Художественный выбор остаётся за редакцией."""
import re

if __package__:
    from .visual import index, read, require, sha, words
else:
    from visual import index, read, require, sha, words


def refs(row, sources, label):
    ids = row.get("sources")
    require(isinstance(ids, list) and all(isinstance(e, str) and e in sources for e in ids)
            and len(ids) == len(set(ids)), f"{label} · проверьте ссылки E")
    return set(ids)


def check_archive(evidence, lines, sources):
    reviews = evidence.get("reviews")
    require(isinstance(reviews, list) and len(reviews) == 3, "Нужны три отчёта 2.1")
    roles, covered = set(), set()
    for row in reviews:
        words(row, ("role", "finding", "gap"), "Поиск 2.1")
        roles.add(row["role"])
        covered.update(refs(row, sources, row["role"]))
    require(roles == {"documents", "objects", "witnesses"}, "Проверьте направления поиска 2.1")
    require(covered == set(sources), "В досье есть источники вне отчётов 2.1")


def check_type(label, text, spoken):
    words(text, ("purpose", "loss", "operation", "static"), label)
    require(text["purpose"] in {"orientation", "comparison", "evidence", "prop", "exception"},
            f"{label} · неизвестная задача надписи")
    strings = text.get("text")
    require(isinstance(strings, list) and strings and
            all(isinstance(s, str) and s.strip() for s in strings), f"{label} · нет текста")
    if any(normalize(s) in spoken for s in strings + [" ".join(strings)]):
        require(text["purpose"] == "exception", f"{label} · необоснованное повторение реплики")
    if text["purpose"] == "exception":
        words(text, ["why_cc_insufficient"], label)


def normalize(s):
    return " ".join(re.findall(r"\w+", s.casefold()))


def check_pair(root, story, lines, sources):
    resonance = read(root / "resonance.json")
    path = root / "derivatives.json"
    proposal = read(path)
    threads = index(resonance["threads"], "id", "C")
    ideas = index(proposal["ideas"], "id", "D")
    order = {rid: i for i, rid in enumerate(lines)}
    spoken = {normalize(r["text"]) for r in story["lines"]} - {""}
    require(threads and ideas, "Нет карты связей или предложений 2.2")

    def span(label, start, end):
        require(start in order and end in order and order[start] <= order[end],
                f"{label} · проверьте порядок строк в story.json")

    for cid, row in threads.items():
        words(row, "setup payoff need shift gesture risk".split(), cid)
        span(cid, row["setup"], row["payoff"])
        refs(row, sources, cid)

    for did, row in ideas.items():
        words(row, ("title kind mode thread start reveal basis limit before action after "
                    "gain method assets fallback test").split(), did)
        require(row["thread"] in threads, f"{did} · неизвестная связь C")
        span(did, row["start"], row["reveal"])
        require(row["kind"] in {"broll", "model", "animation", "type"}, f"{did} · тип материала")
        require(row["mode"] in {"observation", "reconstruction", "diagram", "fiction"},
                f"{did} · тип достоверности")
        ids = refs(row, sources, did)
        require(ids or row["mode"] == "fiction", f"{did} · нет фактической опоры")
        require(all(sources[e]["status"] == "verified" for e in ids), f"{did} · непроверенный факт")
        if row["kind"] == "type" or "lettering" in row:
            check_type(did, row.get("lettering"), spoken)

    decisions = index(resonance["decisions"], "idea", "D")
    require(decisions.keys() == ideas.keys(), "Нужен отдельный ответ напарника для каждой идеи")
    for did, row in decisions.items():
        words(row, ["verdict", "reason"], did)
        require(row["verdict"] in {"try", "reserve", "cut"}, f"{did} · незавершённая проверка")
    require(resonance.get("reviewed_sha256") == sha(path.read_bytes()),
            "Изменились предложения 2.2. Верните файл редактору эмоциональной связи")
    return dict(resonance=resonance, derivatives=proposal)

def check_choices(beats, pair):
    """Выбор необязателен. Указанные ссылки должны вести на проверенные предложения."""
    decisions = {d["idea"]: d for d in pair["resonance"]["decisions"]}
    for beat in beats:
        selected = beat.get("materials", [])
        rejected = index(beat.get("rejected", []), "idea", "D")
        require(isinstance(selected, list) and all(isinstance(i, str) and i in decisions for i in selected)
                and len(set(selected)) == len(selected), f'{beat["id"]} · неверный выбор D')
        for did in selected:
            require(decisions[did]["verdict"] != "cut", f"{did} · предложение исключено на 2.2")
            if decisions[did]["verdict"] == "reserve":
                words(beat.get("conditions", {}), [did], f'{beat["id"]} · условие для резерва')
        for did, note in rejected.items():
            require(did in decisions and did not in selected, f"{did} · проверьте отказ")
            words(note, ["reason"], did)
