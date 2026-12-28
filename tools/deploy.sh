#!/usr/bin/env bash
# Déploie le CRM sur le cluster courant. Les secrets viennent de .env (jamais versionné).
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; . ./.env; set +a

kubectl apply -f k8s/00-namespaces.yaml
for ns in crm crm-data; do
  kubectl -n $ns create secret generic crm-db --from-literal=password="$POSTGRES_PASSWORD" --dry-run=client -o yaml | kubectl apply -f -
done
kubectl -n crm create secret generic crm-jwt --from-literal=secret="$JWT_SECRET" --dry-run=client -o yaml | kubectl apply -f -
kubectl -n crm create secret generic crm-users \
  --from-literal=ADMIN_USER="$ADMIN_USER" --from-literal=ADMIN_PASSWORD="$ADMIN_PASSWORD" \
  --from-literal=SALES_USER="$SALES_USER" --from-literal=SALES_PASSWORD="$SALES_PASSWORD" \
  --dry-run=client -o yaml | kubectl apply -f -

kubectl apply -f k8s/10-data.yaml
kubectl -n crm-data rollout status statefulset/kafka --timeout=300s
kubectl apply -f k8s/20-dapr-pubsub.yaml
kubectl apply $(ls k8s/3*.yaml | sed 's/^/-f /') -f k8s/50-hpa.yaml -f k8s/60-istio.yaml
kubectl -n crm rollout status deployment --timeout=600s
echo "CRM déployé : http://localhost:8088/api/"
