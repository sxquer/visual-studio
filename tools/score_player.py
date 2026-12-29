"""Локальная партитура с точными входами реплик, без сетевых запросов."""
import argparse
import base64
import json
import subprocess
from pathlib import Path

if __package__:
    from .narration import check_audio
    from .visual import load, pipeline, read, stage_number
else:
    from narration import check_audio
    from visual import load, pipeline, read, stage_number


def player(root):
    load(root, stage_number(pipeline(root), "2.2.1"))
    check_audio(root)
    story = read(root / "story.json")
    score = read(root / "score.json")
    take = read(root / "narration.json")
    polished = (root / "performance.json").exists()
    if polished:
        load(root, stage_number(pipeline(root), "2.2.2"))
        check_audio(root, "performance")
    cut = read(root / "performance.json") if polished else take
    moments = {t["line_id"]: t for t in cut.get("critique", [])}
    segments = []
    for row, line, t, after in zip(score["lines"], story["lines"], take["timings"], cut["timings"]):
        rid = row["line_id"]
        gaps = [g for g in cut.get("pauses", []) if g["line_id"] == rid]
        segments.append(dict(**row, clean=line["text"], times=[t["start"], after["start"]],
                             review=moments.get(rid), gaps=gaps))
    doc = dict(title=story["title"], voice=score["voice"], model=score["model"],
               seconds=[take["duration"], cut["duration"]], rows=segments, polished=polished)
    def encode(filename):
        stream = subprocess.check_output([
            "ffmpeg", "-v", "error", "-nostdin", "-i", root / filename,
            "-codec:a", "libmp3lame", "-b:a", "192k", "-f", "mp3", "pipe:1"
        ])
        return base64.b64encode(stream).decode()
    page = Path(__file__).with_name("score_player.html").read_text(encoding="utf8")
    return page.replace("%%TRACK%%", encode("performance.wav" if polished else "narration.wav")).replace(
        "%%RAW%%", encode("narration.wav") if polished else ""
    ).replace("%%SCORE%%", json.dumps(doc, ensure_ascii=False).replace("<", "\\u003c"))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    args = cli.parse_args()
    (args.root / "listen-score.html").write_text(player(args.root), encoding="utf8")
