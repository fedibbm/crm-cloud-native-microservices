#!/usr/bin/env bash
# Nouvelle version sous trafic : deal-service 1.0.0 -> 1.1.0, retour arrière, puis 1.1.0 à nouveau.
# k6 envoie 20 req/s sur deal-service pendant toute la durée ; on compte les requêtes en échec.
# Usage : tools/test_rollout.sh [results/rollout.txt]
set -euo pipefail
cd "$(dirname "$0")/.."
. tools/lib.sh
out=${1:-results/rollout.txt}
t0=$(now)
el() { python3 -c "print(f'{$(now)-$t0:6.1f}')"; }
img() { k -n crm get deploy deal-service -o jsonpath='{.spec.template.spec.containers[0].image}'; }
step() {  # $1 = action, $2 = motif pour l'historique
  local a b
  a=$(now)
  eval "$1" >/dev/null
  k -n crm annotate deploy/deal-service kubernetes.io/change-cause="$2" --overwrite >/dev/null
  k -n crm rollout status deploy/deal-service --timeout=300s >/dev/null
  b=$(now)
  echo "$(el) s  $2 : $(img), terminé en $(python3 -c "print(round($b-$a,1))") s"
}

{
  CRM_USER=$(grep '^ADMIN_USER=' .env | cut -d= -f2-) CRM_PASSWORD=$(grep '^ADMIN_PASSWORD=' .env | cut -d= -f2-) \
    k6 run --quiet --summary-export results/rollout-k6.json loadtest/rollout.js > results/rollout-k6.txt 2>&1 &
  k6pid=$!
  echo "# Mise à jour progressive de deal-service sous 20 req/s ($(date -Iseconds))"
  echo "$(el) s  départ : $(img)"
  sleep 25
  step "k -n crm apply -f k8s/21-dapr-resiliency.yaml -f k8s/31-deal-service.yaml" "passage en 1.1.0 (appel par Dapr, erreur 503)"
  sleep 20
  step "k -n crm rollout undo deploy/deal-service" "retour arrière vers 1.0.0"
  sleep 20
  step "k -n crm apply -f k8s/31-deal-service.yaml" "retour en 1.1.0"
  wait "$k6pid" || true   # k6 sort en erreur si le seuil de 1 % d'échecs est dépassé
  echo "$(el) s  fin du trafic k6"
  python3 - <<'EOF'
import json
m = json.load(open('results/rollout-k6.json'))['metrics']
f = m['http_req_failed']; d = m['http_req_duration']; r = m['http_reqs']
print(f"requêtes : {r['count']}, en échec : {f.get('passes', 0)} ({f['value']*100:.2f} %)")
print(f"latence : médiane {d['med']:.1f} ms, p95 {d['p(95)']:.1f} ms, max {d['max']:.0f} ms")
EOF
  echo
  echo "## kubectl rollout history deploy/deal-service"
  k -n crm rollout history deploy/deal-service
} | tee "$out"
