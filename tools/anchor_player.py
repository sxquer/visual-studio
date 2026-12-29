"""Собрать локальную страницу просмотра рядом с anchors.mp4."""
import argparse
import base64
import json
import subprocess
from pathlib import Path

if __package__:
    from .visual import read, load, pipeline, stage_number
    from .anchors import check_video
else:
    from visual import read, load, pipeline, stage_number
    from anchors import check_video


def player(root, poster=None):
    load(root, stage_number(pipeline(root), "2.3"))
    data = read(root / "anchors.json")
    check_video(root)
    rows = data["anchors"]
    image = next((r for r in rows if r["id"] == poster), rows[0])
    still = subprocess.check_output(["ffmpeg", "-v", "error", "-ss", str(image["reveal"] / data["fps"]),
                                    "-i", root / "anchors.mp4", "-frames:v", "1", "-vf", "scale=1120:-2",
                                    "-c:v", "mjpeg", "-q:v", "4", "-f", "image2pipe", "-"])
    data["title"] = read(root / "story.json")["title"]
    src = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    page = Path(__file__).with_name("anchor_player.html").read_text(encoding="utf8")
    return page.replace("%%POSTER%%", base64.b64encode(still).decode()).replace("%%DATA%%", src)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("--poster")
    args = p.parse_args()
    (args.root / "watch.html").write_text(player(args.root, args.poster), encoding="utf8")
