"""notification-service : transforme les événements métier en notifications lisibles.

Consomme customer-created, deal-won et invoice-issued (via Dapr), garde les
200 dernières notifications dans Redis et compte les événements reçus par type.
"""
import json
import logging
import os
from datetime import datetime, timezone

import redis
from fastapi import FastAPI, Query
from prometheus_client import Counter
from prometheus_fastapi_instrumentator import Instrumentator

log = logging.getLogger("notification-service")
logging.basicConfig(level=logging.INFO)

PUBSUB = os.getenv("DAPR_PUBSUB", "pubsub")
KEY = "crm:notifications"
KEEP = 200

r = redis.Redis.from_url(os.getenv("REDIS_URL", "redis://localhost:6379/0"), decode_responses=True)
received = Counter("crm_events_received_total", "Événements métier reçus", ["topic"])

app = FastAPI(title="notification-service",
              description="Notifications générées à partir des événements du CRM", docs_url="/docs")
Instrumentator().instrument(app).expose(app, endpoint="/metrics")


MONTHS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
          "août", "septembre", "octobre", "novembre", "décembre"]


def money(v) -> str:
    """18500 -> '18 500,000 TND' (espace fine insécable, virgule décimale)."""
    return f"{float(v):,.3f}".replace(",", "\u202f").replace(".", ",") + " TND"


def day(iso: str) -> str:
    """'2027-01-24' -> '24 janvier 2027'."""
    y, m, d = (int(x) for x in iso[:10].split("-"))
    return f"{d} {MONTHS[m - 1]} {y}"


# Un gabarit de message par topic : texte court, qui dit ce qui s'est passé et pour qui.
TEMPLATES = {
    "customer-created": lambda d: f"Nouveau client : {d['fullName']}"
                                  + (f" ({d['company']})" if d.get("company") not in (None, "None", "") else ""),
    "deal-won": lambda d: f"Affaire gagnée : {d['title']}, {money(d['amount'])}",
    "invoice-issued": lambda d: f"Facture {d['number']} émise : {money(d['amountInclTax'])} TTC,"
                                f" échéance le {day(d['dueDate'])}",
}


@app.get("/health")
def health():
    r.ping()
    return {"status": "UP"}


@app.get("/notifications", tags=["Notifications"], summary="Dernières notifications, la plus récente en premier")
def latest(limit: int = Query(20, ge=1, le=KEEP)):
    return [json.loads(x) for x in r.lrange(KEY, 0, limit - 1)]


@app.get("/dapr/subscribe", include_in_schema=False)
def subscriptions():
    return [{"pubsubname": PUBSUB, "topic": t, "route": f"/events/{t}"} for t in TEMPLATES]


@app.post("/events/{topic}", include_in_schema=False)
def on_event(topic: str, event: dict):
    data = event.get("data", event)
    render = TEMPLATES.get(topic)
    if render is None:
        return {"status": "DROP"}
    note = {"topic": topic, "message": render(data), "at": datetime.now(timezone.utc).isoformat(), "data": data}
    pipe = r.pipeline()
    pipe.lpush(KEY, json.dumps(note, ensure_ascii=False))
    pipe.ltrim(KEY, 0, KEEP - 1)
    pipe.execute()
    received.labels(topic).inc()
    log.info(note["message"])
    return {"status": "SUCCESS"}
