#!/usr/bin/env bash
# Panne du lien synchrone : customer-service arrêté, que devient la création d'une affaire ?
# Usage : tools/test_sync.sh [results/sync-failure.txt]
set -euo pipefail
cd "$(dirname "$0")/.."
. tools/lib.sh
out=${1:-results/sync-failure.txt}
T=$(token)
customer=$(curl -s "$API/customers" -H "Authorization: Bearer $T" | python3 -c 'import sys, json; print(json.load(sys.stdin)[0]["id"])')

{
  echo "# Panne du lien synchrone deal-service -> customer-service ($(date -Iseconds))"
  echo "client utilisé : $customer"
  k -n crm scale deploy/customer-service --replicas=0 >/dev/null
  k -n crm wait --for=delete pod -l app=customer-service --timeout=120s >/dev/null 2>&1 || true
  echo "customer-service : 0 pod"
  # Plusieurs tentatives de suite : en 1.1.0, le disjoncteur Dapr s'ouvre après 5 échecs.
  for n in $(seq "${ATTEMPTS:-7}"); do
    t0=$(now)
    resp=$(curl -s -w '\n%{http_code}' -X POST "$API/deals" \
            -H "Authorization: Bearer $T" -H 'Content-Type: application/json' \
            -d "{\"customerId\":$customer,\"title\":\"Contrat de maintenance annuel\",\"amount\":4800.000}")
    t1=$(now)
    echo "essai $n : POST /api/deals -> HTTP ${resp##*$'\n'} en $(python3 -c "print(round($t1-$t0,2))") s"
    [ "$n" = 1 ] && echo "réponse : ${resp%$'\n'*}"
  done
  echo "GET /api/deals (lecture, sans appel à customer-service) -> HTTP $(curl -s -o /dev/null -w '%{http_code}' "$API/deals" -H "Authorization: Bearer $T")"
} | tee "$out"

# Toujours remettre le service en place, même si le test échoue.
k -n crm scale deploy/customer-service --replicas=1 >/dev/null
k -n crm rollout status deploy/customer-service --timeout=240s >/dev/null
echo "customer-service relancé" | tee -a "$out"
