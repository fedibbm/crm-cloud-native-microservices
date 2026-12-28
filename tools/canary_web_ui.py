#!/usr/bin/env python3
"""Mise en production de l'interface 3.0.0 en canary : 10 %, 50 %, puis 100 % du trafic.

À chaque étape, 200 requêtes réelles vers localhost:8088 ; la version qui répond est lue dans la page
(<meta name="crm-version">). L'ancienne version (2.0.0) reste déployée pour un retour arrière immédiat.
Usage : tools/canary_web_ui.py   ->  results/canary-web-ui-3.txt
"""
import json, re, subprocess, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CTX, N, OLD, NEW = "kind-crm", 200, "v2", "v3"
lines = []


def log(s):
    print(s, flush=True); lines.append(s)


def k(*a, inp=None, ns="crm"):
    return subprocess.run(["kubectl", "--context", CTX, "-n", ns, *a], input=inp,
                          capture_output=True, text=True, check=True).stdout


def route(old, new):
    vs = json.loads(k("get", "virtualservice", "crm-entry", "-o", "json"))
    i = next(n for n, h in enumerate(vs["spec"]["http"]) if not h.get("match"))
    dests = [(OLD, old), (NEW, new)]
    vs["spec"]["http"][i] = {"route": [{"destination": {"host": "web-ui", "subset": s, "port": {"number": 8080}}, "weight": w}
                                       for s, w in dests]}
    for f in ("resourceVersion", "managedFields", "generation", "creationTimestamp", "uid"):
        vs["metadata"].pop(f, None)
    k("replace", "-f", "-", inp=json.dumps(vs))


def sample():
    c = {}
    for _ in range(N):
        try:
            body = urllib.request.urlopen("http://localhost:8088/", timeout=5).read().decode()
            v = re.search(r'crm-version" content="([0-9.]+)', body)
            key = v.group(1) if v else "sans version"
        except Exception:
            key = "échec"
        c[key] = c.get(key, 0) + 1
    return c


log(f"# Interface 3.0.0 en canary, {N} requêtes par étape ({time.strftime('%Y-%m-%d %H:%M')})")
# 1. nouvelle version déployée à côté de l'ancienne, sans trafic
vs = json.loads(k("get", "virtualservice", "crm-entry", "-o", "json"))
i = next(n for n, h in enumerate(vs["spec"]["http"]) if not h.get("match"))
vs["spec"]["http"][i] = {"route": [{"destination": {"host": "web-ui", "subset": OLD, "port": {"number": 8080}}, "weight": 100}]}
for f in ("resourceVersion", "managedFields", "generation", "creationTimestamp", "uid"):
    vs["metadata"].pop(f, None)
k("replace", "-f", "-", inp=json.dumps(vs))
subprocess.run(["kubectl", "--context", CTX, "apply", "-f", str(ROOT / "k8s/38-web-ui.yaml")], check=True, capture_output=True)
k("rollout", "status", "deploy/web-ui-v3", "--timeout=120s")
dr = [d for d in Path(ROOT / "k8s/60-istio.yaml").read_text().split("\n---") if "kind: DestinationRule" in d and "name: web-ui" in d][0]
k("apply", "-f", "-", inp=dr)
time.sleep(5)
for old, new in [(100, 0), (90, 10), (50, 50), (0, 100)]:
    route(old, new)
    time.sleep(6)
    c = sample()
    log(f"poids 2.0.0/3.0.0 = {old:>3}/{new:<3} -> " + ", ".join(f"{v} : {n}" for v, n in sorted(c.items())))
(ROOT / "results" / "canary-web-ui-3.txt").write_text("\n".join(lines) + "\n")
