"""Обновить данные в автономной тетради этого примера после приёмки пары."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parents[1]))
from tools.visual import current, load, read, require


def update():
    require(len(current(ROOT)) >= 2, "Сначала примите результаты пары")
    load(ROOT, 2)
    data = dict(returned=read(ROOT / "revision.json")["returned"],
                evidence=read(ROOT / "evidence.json"),
                lines={r["line_id"]: r["text"] for r in read(ROOT / "story.json")["lines"]},
                ideas=read(ROOT / "derivatives.json")["ideas"],
                **read(ROOT / "resonance.json"))
    data = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    path = ROOT / "study.html"
    start = '<script id="data" type="application/json">'
    html = path.read_text(encoding="utf8")
    left, right = html.split(start)
    _, footer = right.split("</script>", 1)
    return path, left + start + data + "</script>" + footer


if __name__ == "__main__":
    path, text = update()
    path.write_text(text, encoding="utf8")
