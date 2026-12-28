"""activity-service : appels, rendez-vous et tâches de suivi liés aux clients.

S'abonne à customer-created (via Dapr) pour planifier automatiquement
un appel de bienvenue deux jours ouvrés après la création du client.
"""
import logging
import os
from datetime import datetime, timedelta, timezone
from enum import Enum

from fastapi import Depends, FastAPI, HTTPException, Query
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import Activity, Base, SessionLocal, engine

log = logging.getLogger("activity-service")
logging.basicConfig(level=logging.INFO)
PUBSUB = os.getenv("DAPR_PUBSUB", "pubsub")

app = FastAPI(
    title="activity-service",
    description="Appels, rendez-vous et tâches de suivi des clients",
    docs_url="/docs",
)
Instrumentator().instrument(app).expose(app, endpoint="/metrics")


@app.on_event("startup")
def create_tables() -> None:
    Base.metadata.create_all(engine)


def session():
    with SessionLocal() as s:
        yield s


class Kind(str, Enum):
    CALL = "CALL"
    MEETING = "MEETING"
    EMAIL = "EMAIL"
    TASK = "TASK"


class ActivityIn(BaseModel):
    customer_id: int = Field(gt=0)
    kind: Kind
    subject: str = Field(min_length=1, max_length=200)
    notes: str | None = None
    due_at: datetime


class ActivityOut(ActivityIn):
    id: int
    done: bool
    created_at: datetime
    overdue: bool

    @classmethod
    def of(cls, a: Activity) -> "ActivityOut":
        due = a.due_at if a.due_at.tzinfo else a.due_at.replace(tzinfo=timezone.utc)
        return cls(id=a.id, customer_id=a.customer_id, kind=a.kind, subject=a.subject, notes=a.notes,
                   due_at=due, done=a.done, created_at=a.created_at,
                   overdue=not a.done and due < datetime.now(timezone.utc))


def next_business_day(start: datetime, days: int) -> datetime:
    d = start
    while days > 0:
        d += timedelta(days=1)
        if d.weekday() < 5:  # lundi à vendredi
            days -= 1
    return d.replace(hour=10, minute=0, second=0, microsecond=0)


@app.get("/health")
def health():
    return {"status": "UP"}


@app.get("/activities", response_model=list[ActivityOut], tags=["Activités"],
         summary="Lister les activités, filtrables par client ou par statut")
def list_activities(customer_id: int | None = None, pending_only: bool = Query(False),
                    s: Session = Depends(session)):
    q = select(Activity).order_by(Activity.due_at)
    if customer_id is not None:
        q = q.where(Activity.customer_id == customer_id)
    if pending_only:
        q = q.where(Activity.done.is_(False))
    return [ActivityOut.of(a) for a in s.scalars(q)]


@app.post("/activities", response_model=ActivityOut, status_code=201, tags=["Activités"],
          summary="Planifier une activité")
def create_activity(body: ActivityIn, s: Session = Depends(session)):
    a = Activity(**body.model_dump(), done=False, created_at=datetime.now(timezone.utc))
    s.add(a)
    s.commit()
    return ActivityOut.of(a)


@app.patch("/activities/{activity_id}/done", response_model=ActivityOut, tags=["Activités"],
           summary="Marquer une activité comme faite")
def complete(activity_id: int, s: Session = Depends(session)):
    a = s.get(Activity, activity_id)
    if a is None:
        raise HTTPException(404, f"Activité {activity_id} introuvable")
    a.done = True
    s.commit()
    return ActivityOut.of(a)


# --- Abonnement Dapr -------------------------------------------------------

@app.get("/dapr/subscribe", include_in_schema=False)
def subscriptions():
    return [{"pubsubname": PUBSUB, "topic": "customer-created", "route": "/events/customer-created"}]


@app.post("/events/customer-created", include_in_schema=False)
def on_customer_created(event: dict, s: Session = Depends(session)):
    data = event.get("data", event)
    now = datetime.now(timezone.utc)
    a = Activity(customer_id=int(data["customerId"]), kind="CALL",
                 subject=f"Appel de bienvenue : {data.get('fullName', 'nouveau client')}",
                 notes="Créée automatiquement à l'arrivée du client.",
                 due_at=next_business_day(now, 2), done=False, created_at=now)
    s.add(a)
    s.commit()
    log.info("Appel de bienvenue planifié pour le client %s", data["customerId"])
    return {"status": "SUCCESS"}
