#!/usr/bin/env python3
"""Délai de détection (MTTD) : combien de temps entre une panne provoquée et l'alerte Prometheus ?

Chaque scénario passe par la salle de contrôle (mêmes actions que les boutons), attend qu'une alerte
« firing » vise le service, puis répare et attend le retour à la normale.
Usage : tools/test_alertes.py   ->  results/alertes.csv
"""
import csv, json, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = "http://localhost:8088"
env = dict(l.split("=", 1) for l in (ROOT / ".env").read_text().splitlines() if "=" in l and not l.startswith("#"))


def token():
    req = urllib.request.Request(BASE + "/api/auth/login", json.dumps(
        {"username": env["ADMIN_USER"], "password": env["ADMIN_PASSWORD"]}).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req))["accessToken"]


TOK = token()


def call(path, body=None):
    req = urllib.request.Request(BASE + path, json.dumps(body).encode() if body else None,
                                 {"Content-Type": "application/json", "Authorization": "Bearer " + TOK})
    return json.load(urllib.request.urlopen(req, timeout=10))


def last_incident():
    return call("/control/api/state")["incidents"][-1]


SCENARIOS = [
    ("pod supprimé", {"type": "kill", "service": "product-service"}, None),
    ("service arrêté", {"type": "stop", "service": "invoice-service"}, {"type": "start", "service": "invoice-service"}),
    ("latence de 3 s", {"type": "delay"}, {"type": "undelay"}),
    ("lien deal → customer coupé", {"type": "cut"}, {"type": "uncut"}),
]

import os
only = os.environ.get("SEULEMENT")          # ex. SEULEMENT=4 pour rejouer le 4e scénario seul
rows = []
for n, (name, action, repair) in enumerate(SCENARIOS, 1):
    if only and str(n) != only:
        continue
    call("/control/api/action", action)
    t0 = time.time()
    inc = last_incident()
    while time.time() - t0 < 150 and not inc.get("detecte") and inc["en_cours"]:
        time.sleep(2); inc = last_incident()
    if repair:
        call("/control/api/action", repair)
    while time.time() - t0 < 400 and inc["en_cours"]:
        time.sleep(3); inc = last_incident()
    det = round(inc["detecte"] - inc["debut"], 1) if inc.get("detecte") else None
    rep = round(inc["repare"] - inc["debut"], 1) if inc.get("repare") else None
    row = {"panne": name, "service": inc["service"], "alerte": inc.get("alerte") or "aucune",
           "detection_s": det if det is not None else "", "retour_s": rep if rep is not None else "",
           "erreurs": inc.get("erreurs", 0)}
    print(row, flush=True)
    rows.append(row)
    time.sleep(60)          # laisser les alertes se résorber avant le scénario suivant

out = ROOT / "results" / os.environ.get("SORTIE", "alertes.csv")
with out.open("w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
print("écrit", out)
