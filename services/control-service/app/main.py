"""Salle de contrôle « Cassez mon CRM ».

Une page (/control/) montre l'architecture en direct : chaque requête de l'activité simulée et chaque
événement Kafka y circule. Des boutons provoquent des pannes réelles sur le cluster (pod supprimé,
service arrêté, lien coupé par Istio, latence injectée) ; le service mesure ensuite combien de temps
le CRM met à revenir.

Garde-fous : seul un jeton ADMIN peut agir ; le compte de service Kubernetes n'a de droits que dans
l'espace crm, et seulement sur les services métier de la liste TARGETS.
"""
import os, random, threading, time, uuid
from collections import deque
from pathlib import Path

from concurrent.futures import ThreadPoolExecutor

import httpx, jwt
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse, PlainTextResponse
from kubernetes import client, config
from pydantic import BaseModel

NS = "crm"
API = os.environ.get("CRM_API", "http://api-gateway:8080/api")
NOTIF = os.environ.get("NOTIF_URL", "http://notification-service:8080/notifications")
PROM = os.environ.get("PROM_URL", "http://prometheus.istio-system:9090")
JWT_SECRET = os.environ.get("JWT_SECRET", "dev-only-secret-change-me-0123456789abcdef")
TARGETS = ["customer-service", "deal-service", "product-service", "invoice-service",
           "activity-service", "notification-service"]
CUT_POLICY = "chaos-coupure-deal-customer"
STATIC = Path(__file__).parent / "static"

app = FastAPI(title="control-service", docs_url="/control/docs", openapi_url="/control/openapi.json")
lock = threading.Lock()

# ---------------------------------------------------------------------------------------------
# Kubernetes (compte de service limité à l'espace crm)
try:
    config.load_incluster_config()
except config.ConfigException:
    config.load_kube_config(context=os.environ.get("KCTX", "kind-crm"))
core, apps, custom = client.CoreV1Api(), client.AppsV1Api(), client.CustomObjectsApi()


def admin(authorization: str = Header(default="")):
    """Accepte uniquement un jeton signé par auth-service et portant le rôle ADMIN."""
    token = authorization.removeprefix("Bearer ").strip()
    try:
        claims = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(401, "Jeton absent ou expiré : reconnectez-vous.")
    if claims.get("role") != "ADMIN":
        raise HTTPException(403, "Réservé au compte administrateur.")
    return claims["sub"]


def pods_of(svc):
    out = []
    for p in core.list_namespaced_pod(NS, label_selector=f"app={svc}").items:
        ready = any(c.type == "Ready" and c.status == "True" for c in (p.status.conditions or []))
        state = "arrêt" if p.metadata.deletion_timestamp else ("prêt" if ready else "démarrage")
        restarts = max((c.restart_count for c in (p.status.container_statuses or [])), default=0)
        out.append({"name": p.metadata.name, "state": state, "restarts": restarts})
    return out


def scale(svc, n):
    apps.patch_namespaced_deployment_scale(svc, NS, {"spec": {"replicas": n}})


def cut_link(on: bool):
    """Coupe l'invocation Dapr vers customer-service : refus du port 50002 (gRPC entre sidecars Dapr)."""
    grp, ver, plural = "security.istio.io", "v1", "authorizationpolicies"
    if on:
        body = {"apiVersion": f"{grp}/{ver}", "kind": "AuthorizationPolicy",
                "metadata": {"name": CUT_POLICY, "namespace": NS, "labels": {"crm/chaos": "true"}},
                "spec": {"selector": {"matchLabels": {"app": "customer-service"}}, "action": "DENY",
                         "rules": [{"to": [{"operation": {"ports": ["50002"]}}]}]}}
        try:
            custom.create_namespaced_custom_object(grp, ver, NS, plural, body)
        except client.ApiException as e:
            if e.status != 409:
                raise
    else:
        try:
            custom.delete_namespaced_custom_object(grp, ver, NS, plural, CUT_POLICY)
        except client.ApiException as e:
            if e.status != 404:
                raise


def delay(on: bool, seconds: float = 3.0):
    """Ajoute (ou retire) un délai fixe sur toutes les requêtes vers customer-service (VirtualService)."""
    grp, ver, plural = "networking.istio.io", "v1", "virtualservices"
    vs = custom.get_namespaced_custom_object(grp, ver, NS, plural, "customer-service")
    for route in vs["spec"]["http"]:
        if on:
            route["fault"] = {"delay": {"fixedDelay": f"{seconds}s", "percentage": {"value": 100}}}
        else:
            route.pop("fault", None)
    custom.replace_namespaced_custom_object(grp, ver, NS, plural, "customer-service", vs)


def faults():
    vs = custom.get_namespaced_custom_object("networking.istio.io", "v1", NS, "virtualservices", "customer-service")
    try:
        custom.get_namespaced_custom_object("security.istio.io", "v1", NS, "authorizationpolicies", CUT_POLICY)
        cut = True
    except client.ApiException:
        cut = False
    return {"coupure": cut, "latence": any("fault" in r for r in vs["spec"]["http"])}


# ---------------------------------------------------------------------------------------------
# Activité simulée : un commercial qui travaille, environ 6 requêtes par seconde
FIRST = ["Sami", "Leila", "Karim", "Amira", "Youssef", "Rania", "Hichem", "Nour", "Mehdi", "Ines"]
LAST = ["Trabelsi", "Ben Salah", "Gharbi", "Jaziri", "Mejri", "Chaabane", "Ben Ammar", "Haddad"]
COMPANIES = ["Huilerie du Sahel", "Sotudis", "Agrimed", "Textiles Monastir", "Carthage Logistique",
             "Atlas Emballage", "Médina Conseil", "Djerba Hôtels"]
CITIES = ["Tunis", "Sfax", "Sousse", "Monastir", "Nabeul", "Bizerte", "Gabès"]
DEALS = ["Contrat de maintenance annuel", "Équipement de 12 postes", "Licence logicielle 3 ans",
         "Formation des équipes", "Extension du parc d'imprimantes", "Audit réseau"]
READS = [("customer-service", "/customers?q={w}"), ("deal-service", "/deals"),
         ("product-service", "/products"), ("invoice-service", "/invoices"),
         ("activity-service", "/activities"), ("notification-service", "/notifications")]

requests_log = deque(maxlen=4000)      # (id, t, service, statut, durée ms, chemin)
# La simulation démarre arrêtée : elle écrit dans les bases (clients, affaires), on l'active pour une démonstration.
state = {"simulation": os.environ.get("SIMULATION", "off") == "on", "token": None, "token_t": 0, "pending": {}, "invoiced": set(), "last_inv_ok": None}
incidents = []                          # pannes provoquées et leur réparation
POOL = ThreadPoolExecutor(max_workers=8)   # nombre de fils borné : la mémoire reste stable même si l'API ralentit
events_log = deque(maxlen=200)          # notifications vues (événements Kafka)
alerts_now = []                         # alertes Prometheus en cours (pending ou firing)


def sales_token():
    if state["token"] and time.time() - state["token_t"] < 50 * 60:
        return state["token"]
    r = httpx.post(f"{API}/auth/login", timeout=5,
                   json={"username": os.environ["SALES_USER"], "password": os.environ["SALES_PASSWORD"]})
    state["token"], state["token_t"] = r.json()["accessToken"], time.time()
    return state["token"]


def call(svc, method, path, **kw):
    t0 = time.time()
    try:
        r = httpx.request(method, API + path, timeout=12,
                          headers={"Authorization": "Bearer " + sales_token()}, **kw)
        code, body = r.status_code, (r.json() if r.headers.get("content-type", "").startswith("application/json") else None)
    except Exception:
        code, body = 0, None
    rec = {"id": uuid.uuid4().hex[:8], "t": t0, "svc": svc, "code": code,
           "ms": round((time.time() - t0) * 1000), "path": f"{method} {path.split('?')[0]}"}
    with lock:
        requests_log.append(rec)
    note_outcome(svc, code, t0)
    return code, body


def simulation_loop():
    i, last_deal, last_customer = 0, 0.0, 0.0
    while True:
        if not state["simulation"]:
            time.sleep(0.5); continue
        try:
            svc, path = READS[i % len(READS)]; i += 1
            POOL.submit(call, svc, "GET", path.format(w=random.choice(CITIES)))
            now = time.time()
            if now - last_deal > 60:          # une affaire gagnée par minute
                last_deal = now
                POOL.submit(win_a_deal)
            if now - last_customer > 300:     # un client toutes les cinq minutes
                last_customer = now
                POOL.submit(new_customer)
        except Exception:
            pass
        time.sleep(1 / 6)


def new_customer():
    f, l = random.choice(FIRST), random.choice(LAST)
    tag = uuid.uuid4().hex[:5]
    call("customer-service", "POST", "/customers", json={
        "fullName": f"{f} {l}", "email": f"{f.lower()}.{tag}@exemple.tn",
        "phone": f"+216 71 555 {random.randint(0, 999):03d}", "company": random.choice(COMPANIES),
        "city": random.choice(CITIES)})


def win_a_deal():
    code, customers = call("customer-service", "GET", "/customers")
    if code != 200 or not customers:
        return
    c = random.choice(customers)
    code, deal = call("deal-service", "POST", "/deals", json={
        "customerId": c["id"], "title": random.choice(DEALS),
        "amount": round(random.randint(8, 120) * 250.0, 3)})
    if code == 201 and deal:
        code, _ = call("deal-service", "PATCH", f"/deals/{deal['id']}/stage", json={"stage": "WON"})
        if code == 200:
            with lock:
                state["pending"][deal["id"]] = time.time()


def business_loop():
    """Affaires gagnées par la simulation et pas encore facturées."""
    while True:
        try:
            code, invoices = call("invoice-service", "GET", "/invoices")
            if code == 200:
                done = {inv.get("dealId") for inv in invoices}
                with lock:
                    for d in [d for d in state["pending"] if d in done]:
                        state["pending"].pop(d)
                    state["last_inv_ok"] = time.time()
        except Exception:
            pass
        time.sleep(3)


def events_loop():
    seen = set()
    while True:
        try:
            for n in httpx.get(NOTIF + "?limit=20", timeout=3).json():
                key = n["at"] + n["topic"]
                if key not in seen:
                    seen.add(key)
                    with lock:
                        events_log.append({"t": time.time(), "topic": n["topic"], "message": n["message"]})
        except Exception:
            pass
        time.sleep(1)


def rfc3339(v):
    """Horodatage Prometheus (« 2026-12-28T18:48:56.397123456Z ») en secondes depuis l'époque, en UTC."""
    import calendar
    base, _, frac = v.rstrip("Z").partition(".")
    try:
        return calendar.timegm(time.strptime(base, "%Y-%m-%dT%H:%M:%S")) + float("0." + (frac or "0"))
    except ValueError:
        return 0.0


def alerts_loop():
    """Lit les alertes de Prometheus ; la première alerte « firing » d'un service date la détection d'une panne."""
    global alerts_now
    while True:
        try:
            data = httpx.get(PROM + "/api/v1/alerts", timeout=3).json()["data"]["alerts"]
            now = time.time()
            cur = []
            for a in data:
                lab = a.get("labels", {})
                svc = lab.get("service") or lab.get("destination_service_name") or ""
                cur.append({"nom": lab.get("alertname"), "service": svc, "etat": a.get("state"),
                            "resume": a.get("annotations", {}).get("summary", "")})
                if a.get("state") == "firing":
                    # seule une alerte née après la panne la détecte (pas une alerte encore active d'avant)
                    active = rfc3339(a.get("activeAt", ""))
                    with lock:
                        for inc in incidents:
                            if (inc.get("detecte") is None and inc.get("repare") is None and svc in inc["cibles"]
                                    and active >= inc["debut"] - 1):
                                inc["detecte"] = now
                                inc["alerte"] = lab.get("alertname")
            alerts_now = cur
        except Exception:
            pass
        time.sleep(3)


# ---------------------------------------------------------------------------------------------
# Incidents : de l'action au retour des réponses 200 pour le service visé
def note_outcome(svc, code, t):
    with lock:
        for inc in incidents:
            if inc["service"] != svc or inc.get("repare") is not None or t < inc["debut"]:
                continue
            if code != 200 and code != 201:
                inc.setdefault("premiere_erreur", t)
                inc["erreurs"] = inc.get("erreurs", 0) + 1
            elif inc.get("premiere_erreur") or t - inc["debut"] > 2:
                # une réponse correcte après l'action : le service est revenu (ou n'est jamais tombé)
                if inc.get("attente_relance") and not inc.get("relance"):
                    continue
                inc["repare"] = t


def open_incident(action, svc, wait_restart=False, cibles=None):
    with lock:
        incidents.append({"id": len(incidents) + 1, "action": action, "service": svc, "debut": time.time(),
                          "attente_relance": wait_restart, "relance": False, "erreurs": 0,
                          "cibles": cibles or [svc], "detecte": None})


class Action(BaseModel):
    type: str
    service: str | None = None


@app.post("/control/api/action")
def act(a: Action, user=Depends(admin)):
    svc = a.service
    if a.type in ("kill", "stop", "start") and svc not in TARGETS:
        raise HTTPException(400, "Service non autorisé pour cette action.")
    if a.type == "kill":
        pod = next((p for p in pods_of(svc) if p["state"] == "prêt"), None)
        if not pod:
            raise HTTPException(409, f"Aucun pod prêt pour {svc}.")
        core.delete_namespaced_pod(pod["name"], NS)
        open_incident("pod supprimé", svc)
    elif a.type == "stop":
        scale(svc, 0)
        open_incident("service arrêté", svc, wait_restart=True)
    elif a.type == "start":
        scale(svc, 1)
        with lock:
            for inc in incidents:
                if inc["service"] == svc and inc["attente_relance"]:
                    inc["relance"] = True
    elif a.type == "cut":
        cut_link(True)
        open_incident("lien deal → customer coupé (Istio)", "deal-service", wait_restart=True,
                      cibles=["deal-service", "customer-service"])
    elif a.type == "uncut":
        cut_link(False)
        with lock:
            for inc in incidents:
                if inc["service"] == "deal-service" and inc["attente_relance"]:
                    inc["relance"] = True
    elif a.type == "delay":
        delay(True)
        open_incident("latence de 3 s sur customer-service", "customer-service", wait_restart=True)
    elif a.type == "undelay":
        delay(False)
        with lock:
            for inc in incidents:
                if inc["service"] == "customer-service" and inc["attente_relance"]:
                    inc["relance"] = True
    elif a.type == "repair":
        cut_link(False); delay(False)
        for s in TARGETS:
            if (apps.read_namespaced_deployment_scale(s, NS).spec.replicas or 0) == 0:
                scale(s, 1)
        with lock:
            for inc in incidents:
                inc["relance"] = True
    elif a.type == "simulation":
        state["simulation"] = not state["simulation"]
    else:
        raise HTTPException(400, "Action inconnue.")
    return {"ok": True, "par": user}


@app.get("/control/api/state")
def snapshot(since: float = 0, user=Depends(admin)):
    now = time.time()
    with lock:                       # copie sous verrou : les fils de simulation écrivent en parallèle
        log_copy = list(requests_log)
    services = {}
    for s in TARGETS + ["api-gateway", "auth-service", "web-ui"]:
        recent = [r for r in log_copy if r["svc"] == s and now - r["t"] < 10]
        ok = sum(r["code"] in (200, 201) for r in recent)
        services[s] = {"pods": pods_of(s), "req_10s": len(recent),
                       "succes": round(100 * ok / len(recent)) if recent else None,
                       "ms_med": sorted(r["ms"] for r in recent)[len(recent) // 2] if recent else None}
    with lock:
        reqs = [r for r in requests_log if r["t"] > since]
        evs = [e for e in events_log if e["t"] > since]
        pend = state["pending"]
        inc = [dict(i, en_cours=i.get("repare") is None) for i in incidents[-8:]]
    return {"t": now, "services": services, "requetes": reqs[-300:], "evenements": evs, "alertes": alerts_now,
            "pannes": faults(), "incidents": inc, "simulation": state["simulation"],
            "attente_facture": {"n": len(pend), "plus_ancienne_s": round(now - min(pend.values())) if pend else 0}}


@app.get("/control/api/incidents.csv", response_class=PlainTextResponse)
def export(user=Depends(admin)):
    lines = ["id,action,service,debut,premiere_erreur,detecte,alerte,repare,detection_s,mttr_s,indisponibilite_s,erreurs"]
    for i in incidents:
        mttr = round(i["repare"] - i["debut"], 1) if i.get("repare") else ""
        down = round(i["repare"] - i["premiere_erreur"], 1) if i.get("repare") and i.get("premiere_erreur") else ""
        det = round(i["detecte"] - i["debut"], 1) if i.get("detecte") else ""
        lines.append(f'{i["id"]},"{i["action"]}",{i["service"]},{i["debut"]:.1f},{i.get("premiere_erreur", "")},'
                     f'{i.get("detecte") or ""},{i.get("alerte", "")},{i.get("repare", "")},{det},{mttr},{down},{i.get("erreurs", 0)}')
    return "\n".join(lines) + "\n"


@app.get("/control/health")
def health():
    return {"status": "UP"}


@app.get("/control/")
@app.get("/control")
def page():
    return FileResponse(STATIC / "index.html")


@app.on_event("startup")
def start_loops():
    for f in (simulation_loop, business_loop, events_loop, alerts_loop):
        threading.Thread(target=f, daemon=True).start()
