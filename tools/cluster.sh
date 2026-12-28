#!/usr/bin/env bash
# Crée le cluster kind « crm » et installe la plateforme : Istio, Dapr, metrics-server,
# Prometheus, Grafana (avec le tableau de bord CRM) et Kiali.
# Prérequis : docker, kind, kubectl, istioctl 1.24.x, dapr CLI.
set -euo pipefail
cd "$(dirname "$0")/.."

kind get clusters | grep -qx crm || kind create cluster --config k8s/kind-cluster.yaml
kubectl config use-context kind-crm

istioctl install -y -f k8s/platform/istio.yaml
# Istio chiffre déjà le trafic entre pods : le mTLS de Dapr ferait double emploi.
dapr init -k --runtime-version 1.14.4 --enable-mtls=false --set global.ha.enabled=false --wait --timeout 300

kubectl apply -f k8s/platform/metrics-server.yaml
python3 tools/gen_dashboard.py
kubectl apply -f k8s/platform/addon-prometheus.yaml -f k8s/platform/addon-jaeger.yaml -f k8s/platform/crm-dashboard.yaml \
  -f k8s/platform/addon-grafana.yaml -f k8s/platform/addon-kiali.yaml
kubectl -n istio-system rollout status deployment --timeout=300s
echo "Plateforme prête. Étape suivante : tools/build.sh puis tools/deploy.sh"
