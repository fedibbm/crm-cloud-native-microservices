#!/usr/bin/env python3
"""Monte la vidéo finale à partir des images du screencast et de marqueurs.json.

Chaque image dure jusqu'à l'image suivante. La montée en charge dure plusieurs minutes en vrai :
ses deux attentes sont accélérées ×6 (la légende le dit à l'écran) ; le passage par Grafana reste
à vitesse réelle.
Usage : python3 tools/video/assemble.py   ->  docs/video/demo_crm.mp4
"""
import json, os, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "docs" / "video" / ("brut-" + os.environ.get("PRISE", "1"))
OUT = ROOT / "docs" / "video" / "demo_crm.mp4"
FAST = 6

m = {x["nom"]: x["t"] for x in json.loads((RAW / "marqueurs.json").read_text())["marqueurs"]}
im = json.loads((RAW / "images.json").read_text())
t, end = im["t"], im["fin"]
cd, cf = m["charge_debut"], m["charge_fin"]
fast = [(cd, cd + 150), (cd + 164, cf)]          # 150 s d'attente, Grafana (14 s) à vitesse réelle, fin de charge


def out_len(a, b):
    """Durée à l'écran de l'intervalle réel [a, b], compte tenu des parties accélérées."""
    d = b - a
    for fa, fb in fast:
        o = max(0, min(b, fb) - max(a, fa))
        d -= o - o / FAST
    return d


lines = []
for i, ti in enumerate(t):
    tn = t[i + 1] if i + 1 < len(t) else end
    lines.append(f"file 'images/{i:06d}.jpg'\nduration {max(out_len(ti, tn), 0.001):.4f}")
lines.append(f"file 'images/{len(t) - 1:06d}.jpg'")          # le démultiplexeur concat ignore la dernière durée
(RAW / "liste.txt").write_text("\n".join(lines) + "\n")
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(RAW / "liste.txt"),
                "-vf", "fps=30,scale=1600:900:flags=lanczos,format=yuv420p", "-c:v", "libx264", "-preset", "medium",
                "-crf", "22", "-movflags", "+faststart", str(OUT)], check=True)
dur = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(OUT)],
                     capture_output=True, text=True).stdout.strip()
print(f"écrit {OUT} ({float(dur):.0f} s, {OUT.stat().st_size / 1e6:.1f} Mo)")
