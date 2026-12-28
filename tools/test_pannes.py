#!/usr/bin/env python3
"""Pannes provoquées et temps de réparation (MTTR) mesurés de l'extérieur.

Pour chaque service et chaque type de panne, un sondeur interroge l'API toutes les 0,25 s
à travers l'entrée Istio, comme le ferait un utilisateur. On provoque la panne, puis on mesure :
  - indisponibilité vue du client : du premier échec à la première réponse 200 qui suit ;
  - temps de réparation (MTTR) : de la panne provoquée à cette première réponse 200.

Types de panne :
  pod       le pod est supprimé (perte d'un nœud, éviction) ; le Deployment en recrée un ;
  processus le processus de l'application s'arrête (plantage) ; le kubelet relance le conteneur.

Usage : tools/test_pannes.py [essais par cas, 3 par défaut]   ->  results/pannes.csv
        ONLY=customer-service:processus OUT=results/x.csv tools/test_pannes.py 1   (un seul cas)
"""
import csv, json, os, subprocess, sys, threading, time, urllib.error, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API = "http://localhost:8088/api"
CTX = "kind-crm"
CASES = [("customer-service", "/customers?q=Sfax"), ("activity-service", "/activities")]
TRIALS = int(sys.argv[1]) if len(sys.argv) > 1 else 3


def k(*args, check=True):
    return subprocess.run(["kubectl", "--context", CTX, "-n", "crm", *args],
                          capture_output=True, text=True, check=check).stdout.strip()


def env(name):
    for line in (ROOT / ".env").read_text().splitlines():
        if line.startswith(name + "="):
            return line.split("=", 1)[1]


def token():
    body = json.dumps({"username": env("ADMIN_USER"), "password": env("ADMIN_PASSWORD")}).encode()
    req = urllib.request.Request(API + "/auth/login", body, {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=10))["accessToken"]


def probe(path, tok, stop, log):
    while not stop.is_set():
        t = time.time()
        try:
            req = urllib.request.Request(API + path, headers={"Authorization": "Bearer " + tok})
            code = urllib.request.urlopen(req, timeout=5).status
        except urllib.error.HTTPError as e:
            code = e.code
        except Exception:
            code = 0
        log.append((t, code))
        time.sleep(max(0, 0.25 - (time.time() - t)))


def live_pod(svc):
    """Le pod en service : ni en cours de suppression, ni non prêt."""
    for p in json.loads(k("get", "pod", "-l", f"app={svc}", "-o", "json"))["items"]:
        ready = any(c["type"] == "Ready" and c["status"] == "True" for c in p["status"].get("conditions", []))
        if ready and not p["metadata"].get("deletionTimestamp"):
            return p
    raise RuntimeError(f"aucun pod prêt pour {svc}")


def inject(svc, kind):
    pod = live_pod(svc)["metadata"]["name"]
    if kind == "pod":
        k("delete", "pod", pod, "--wait=false")
    else:
        # la session exec ne se ferme pas toujours quand le processus 1 meurt : on ne l'attend pas
        try:
            subprocess.run(["kubectl", "--context", CTX, "-n", "crm", "exec", pod, "-c", svc, "--",
                            "sh", "-c", "kill 1"], capture_output=True, timeout=10)
        except subprocess.TimeoutExpired:
            pass
    return pod


def ts(v):
    from datetime import datetime
    return datetime.fromisoformat(v.replace("Z", "+00:00")).timestamp() if v else None


def breakdown(svc, kind, t_inject):
    """Décomposition à partir de l'état du pod (horodatages Kubernetes, à la seconde)."""
    p = live_pod(svc)
    c = next(x for x in p["status"]["containerStatuses"] if x["name"] == svc)
    started = ts(c.get("state", {}).get("running", {}).get("startedAt"))
    ready = next((ts(x["lastTransitionTime"]) for x in p["status"]["conditions"] if x["type"] == "Ready"), None)
    out = dict(redemarrages=c["restartCount"])
    if kind == "processus":
        fin = ts(c.get("lastState", {}).get("terminated", {}).get("finishedAt"))
        out.update(arret_s=round(fin - t_inject, 1) if fin else "",
                   attente_relance_s=round(started - fin, 1) if fin and started else "",
                   demarrage_s=round(ready - started, 1) if ready and started else "")
    else:
        created = ts(p["metadata"]["creationTimestamp"])
        out.update(arret_s="", attente_relance_s=round(started - created, 1) if started else "",
                   demarrage_s=round(ready - started, 1) if ready and started else "")
    return out


def trial(svc, path, kind, n, tok):
    log, stop = [], threading.Event()
    th = threading.Thread(target=probe, args=(path, tok, stop, log)); th.start()
    time.sleep(3)
    t_inject = time.time()
    inject(svc, kind)
    # attendre l'échec puis le retour, 240 s au plus
    deadline = t_inject + 240
    while time.time() < deadline:
        after = [(t, c) for t, c in log if t >= t_inject]
        fails = [t for t, c in after if c != 200]
        if fails and any(c == 200 and t > fails[0] for t, c in after):
            break
        time.sleep(0.5)
    time.sleep(5)
    stop.set(); th.join()
    k("rollout", "status", f"deploy/{svc}", "--timeout=300s")
    k("wait", "--for=condition=Ready", "pod", "-l", f"app={svc}", "--timeout=300s")
    after = [(t, c) for t, c in log if t >= t_inject]
    fails = [(t, c) for t, c in after if c != 200]
    raw = ROOT / "results" / "pannes" / f"{svc}-{kind}-{n}.csv"
    raw.parent.mkdir(exist_ok=True)
    raw.write_text("t_depuis_panne_s,code\n" + "".join(f"{t - t_inject:.2f},{c}\n" for t, c in log))
    br = breakdown(svc, kind, t_inject)
    if not fails:
        return dict(service=svc, panne=kind, essai=n, mttr_s="", indisponibilite_s=0.0, requetes_en_echec=0,
                    codes="aucun échec", **br)
    first_fail = fails[0][0]
    first_ok = next(t for t, c in after if c == 200 and t > first_fail)
    codes = sorted({c for _, c in fails})
    return dict(service=svc, panne=kind, essai=n,
                mttr_s=round(first_ok - t_inject, 1),
                indisponibilite_s=round(first_ok - first_fail, 1),
                requetes_en_echec=len(fails), codes=" ".join(map(str, codes)), **br)


def pin_one_pod():
    """L'HPA réagit au pic de CPU d'un redémarrage Java en ajoutant des pods ; avec plusieurs pods,
    la panne d'un seul ne se voit plus. On fixe donc 1 pod pendant le test (REPLICAS=2 pour mesurer
    justement l'effet d'un second pod)."""
    n = os.environ.get("REPLICAS", "1")
    k("patch", "hpa", "customer-service", "--type=merge", "-p", '{"spec":{"minReplicas":%s,"maxReplicas":%s}}' % (n, n))
    for _ in range(120):
        if k("get", "deploy", "customer-service", "-o", "jsonpath={.status.replicas}") == n:
            break
        time.sleep(2)
    k("rollout", "status", "deploy/customer-service", "--timeout=300s")


def main():
    tok = token()
    rows = []
    pin_one_pod()
    try:
        run(tok, rows)
    finally:
        subprocess.run(["kubectl", "--context", CTX, "apply", "-f", str(ROOT / "k8s" / "50-hpa.yaml")],
                       capture_output=True)
    out = ROOT / os.environ.get("OUT", "results/pannes.csv")
    with out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)
    print("écrit", out)


def run(tok, rows):
    for svc, path in CASES:
        for kind in ("processus", "pod"):
            if os.environ.get("ONLY") and os.environ["ONLY"] != f"{svc}:{kind}":
                continue
            for n in range(1, TRIALS + 1):
                r = trial(svc, path, kind, n, tok)
                print(r, flush=True)
                rows.append(r)
                time.sleep(10)


if __name__ == "__main__":
    main()
