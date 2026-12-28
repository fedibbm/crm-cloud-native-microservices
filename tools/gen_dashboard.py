#!/usr/bin/env python3
"""Génère le tableau de bord Grafana « CRM » et sa ConfigMap (k8s/platform/crm-dashboard.yaml)."""
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
SERVICES = "customer-service|deal-service|product-service|invoice-service|activity-service|notification-service|auth-service|api-gateway"

panels = []


def panel(title, exprs, x, y, w=12, h=8, kind="timeseries", unit="short", legend="{{destination_app}}", desc=""):
    p = {
        "id": len(panels) + 1,
        "type": kind,
        "title": title,
        "description": desc,
        "gridPos": {"x": x, "y": y, "w": w, "h": h},
        "fieldConfig": {"defaults": {"unit": unit, "custom": {"showPoints": "never", "lineWidth": 2, "fillOpacity": 0}}, "overrides": []},
        "options": {"legend": {"displayMode": "list", "placement": "bottom"}},
        "targets": [
            {"refId": chr(65 + i), "expr": e, "legendFormat": legend if isinstance(legend, str) else legend[i]}
            for i, e in enumerate(exprs)
        ],
    }
    if kind == "stat":
        p["options"] = {"reduceOptions": {"calcs": ["lastNotNull"]}, "colorMode": "none", "graphMode": "area"}
    panels.append(p)


dest = f'reporter="destination",destination_workload_namespace="crm",destination_app=~"{SERVICES}"'

panel("Requêtes entrantes (passerelle API)", ['sum(rate(istio_requests_total{reporter="destination",destination_app="api-gateway"}[1m]))'], 0, 0, 6, 5, "stat", "reqps", "total")
panel("Erreurs 5xx (%)", [f'100 * sum(rate(istio_requests_total{{{dest},response_code=~"5.."}}[5m])) / clamp_min(sum(rate(istio_requests_total{{{dest}}}[5m])), 1e-9) or vector(0)'], 6, 0, 6, 5, "stat", "percent", "5xx")
panel("Pods customer-service", ['count(up{namespace="crm",app="customer-service"} == 1)'], 12, 0, 6, 5, "stat", "short", "pods")
panel("Événements reçus depuis le démarrage", ["sum(crm_events_received_total)"], 18, 0, 6, 5, "stat", "short", "événements")

panel("Requêtes par seconde, par service", [f"sum by (destination_app) (rate(istio_requests_total{{{dest}}}[1m]))"], 0, 5, 12, 9, unit="reqps")
panel("Latence p95 par service", [f"histogram_quantile(0.95, sum by (le, destination_app) (rate(istio_request_duration_milliseconds_bucket{{{dest}}}[1m])))"], 12, 5, 12, 9, unit="ms")

panel("Pods prêts par service (autoscaling)", ['count by (app) (up{namespace="crm"} == 1)'], 0, 14, 12, 8, legend="{{app}}",
      desc="Le HPA fait varier customer-service de 1 à 5 pods.")
panel("Événements Kafka traités par sujet", ["sum by (topic) (rate(crm_events_received_total[5m])) * 60"], 12, 14, 12, 8, unit="short", legend="{{topic}} / min")

panel("Mémoire JVM utilisée (heap)", ['sum by (app) (jvm_memory_used_bytes{namespace="crm",area="heap"})'], 0, 22, 12, 8, unit="bytes", legend="{{app}}")
panel("Connexions PostgreSQL actives (HikariCP)", ['sum by (app) (hikaricp_connections_active{namespace="crm"})'], 12, 22, 12, 8, legend="{{app}}")

dashboard = {
    "uid": "crm-overview",
    "title": "CRM – vue d'ensemble",
    "tags": ["crm"],
    "timezone": "browser",
    "schemaVersion": 39,
    "refresh": "10s",
    "time": {"from": "now-30m", "to": "now"},
    "panels": panels,
}

body = json.dumps(dashboard, ensure_ascii=False, indent=2)
(ROOT / "k8s/platform/crm-dashboard.json").write_text(body + "\n", encoding="utf-8")

indented = "\n".join("    " + line for line in body.splitlines())
cm = f"""apiVersion: v1
kind: ConfigMap
metadata:
  name: crm-grafana-dashboards
  namespace: istio-system
data:
  crm-overview.json: |
{indented}
"""
(ROOT / "k8s/platform/crm-dashboard.yaml").write_text(cm, encoding="utf-8")
print("k8s/platform/crm-dashboard.yaml écrit,", len(panels), "panneaux")
