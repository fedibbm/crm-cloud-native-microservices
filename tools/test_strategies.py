#!/usr/bin/env python3
"""Stratégies de déploiement avec Istio : canary, miroir (shadowing), blue-green et retour arrière.

Deux versions de l'interface tournent côte à côte (web-ui v1 1.0.0, web-ui-v2 2.0.0). Le script modifie
la répartition du VirtualService crm-entry, puis envoie 200 requêtes réelles à localhost:8088 et compte
la version qui a répondu (balise <meta name="crm-version"> de la page).
Usage : tools/test_strategies.py   ->  results/strategies.txt
"""
import json, subprocess, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CTX, N = "kind-crm", 200
out_lines = []


def log(s=""):
    print(s, flush=True); out_lines.append(s)


def k(*a, inp=None):
    return subprocess.run(["kubectl", "--context", CTX, "-n", "crm", *a], input=inp,
                          capture_output=True, text=True, check=True).stdout


def route(v1, v2, mirror=False):
    """Réécrit la route par défaut (sans condition) de crm-entry : poids v1/v2 et miroir éventuel vers v2."""
    vs = json.loads(k("get", "virtualservice", "crm-entry", "-o", "json"))
    r = {"route": [{"destination": {"host": "web-ui", "subset": "v1", "port": {"number": 8080}}, "weight": v1},
                   {"destination": {"host": "web-ui", "subset": "v2", "port": {"number": 8080}}, "weight": v2}]}
    if mirror:
        r["mirror"] = {"host": "web-ui", "subset": "v2", "port": {"number": 8080}}
        r["mirrorPercentage"] = {"value": 100.0}
    i = next(n for n, h in enumerate(vs["spec"]["http"]) if not h.get("match"))   # la route par défaut (sans condition)
    vs["spec"]["http"][i] = r
    for f in ("resourceVersion", "managedFields", "generation", "creationTimestamp", "uid"):
        vs["metadata"].pop(f, None)
    k("replace", "-f", "-", inp=json.dumps(vs))


def sample(n=N):
    v1 = v2 = err = 0
    for _ in range(n):
        try:
            body = urllib.request.urlopen("http://localhost:8088/", timeout=5).read().decode()
            if 'content="2.0.0"' in body: v2 += 1
            else: v1 += 1
        except Exception:
            err += 1
    return v1, v2, err


def v2_hits():
    logs = k("logs", "deploy/web-ui-v2", "-c", "web-ui", "--since=1h")
    return sum(1 for l in logs.splitlines() if '"GET / ' in l)


def settle(expect_v2_share, timeout=60):
    """Attend que la nouvelle règle soit appliquée par le proxy d'entrée (propagation Istio)."""
    t0 = time.time()
    while time.time() - t0 < timeout:
        v1, v2, _ = sample(20)
        if (expect_v2_share == 0 and v2 == 0) or (expect_v2_share == 1 and v1 == 0) or 0 < expect_v2_share < 1:
            return round(time.time() - t0, 1)
        time.sleep(1)
    return None


def phase(name, v1w, v2w, mirror=False):
    t0 = time.time()
    route(v1w, v2w, mirror)
    prop = settle(v2w / 100) if v2w in (0, 100) else (time.sleep(8) or None)
    before = v2_hits() if mirror else None
    v1, v2, err = sample()
    extra = ""
    if mirror:
        extra = f", copies reçues par v2 : {v2_hits() - before}"
    log(f"{name:<34} poids {v1w:>3}/{v2w:<3} -> v1 {v1:>3}, v2 {v2:>3}, échecs {err}{extra}"
        + (f" (règle appliquée en {prop} s)" if prop is not None else ""))


log(f"# Stratégies de déploiement de l'interface, {N} requêtes par étape ({time.strftime('%Y-%m-%d %H:%M')})")
phase("Référence : v1 seule", 100, 0)
phase("Canary 10 %", 90, 10)
phase("Canary 50 %", 50, 50)
phase("Miroir : v1 répond, v2 reçoit copie", 100, 0, mirror=True)
phase("Blue-green : bascule vers v2", 0, 100)
phase("Retour arrière : bascule vers v1", 100, 0)
phase("Promotion finale : v2", 0, 100)
(ROOT / "results" / "strategies.txt").write_text("\n".join(out_lines) + "\n")
# La route de production (interface 3.0.0) est celle du dépôt : on la remet en place.
subprocess.run(["kubectl", "--context", CTX, "apply", "-f", str(ROOT / "k8s/60-istio.yaml")], check=True, capture_output=True)
