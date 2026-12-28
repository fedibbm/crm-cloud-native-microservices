#!/usr/bin/env bash
# Réparation après expiration des certificats du maillage (machine restée en veille plus de 24 h).
# Recrée les pods un par un : chaque nouveau proxy demande un certificat neuf à istiod.
# Un pod à la fois, sans pod supplémentaire, pour ne pas dépasser la mémoire de la machine.
# Usage : tools/renew_mesh.sh [results/renew-mesh.txt]
set -euo pipefail
cd "$(dirname "$0")/.."
. tools/lib.sh
out=${1:-results/renew-mesh.txt}
t0=$(now)
el() { python3 -c "print(f'{$(now)-$t0:6.1f}')"; }

renew() {  # $1 = espace de noms, $2 = déploiement
  k -n "$1" delete pod -l app="$2" --wait=false >/dev/null
  sleep 2
  k -n "$1" rollout status deploy/"$2" --timeout=300s >/dev/null
  echo "$(el) s  $1/$2 prêt"
}

{
  echo "# Renouvellement des certificats du maillage ($(date -u -Iseconds))"
  renew istio-system istio-ingressgateway
  for d in web-ui auth-service api-gateway customer-service deal-service product-service \
           invoice-service activity-service notification-service; do
    renew crm "$d"
  done
  code=$(curl -s -o /dev/null -w '%{http_code}' "$API/../")
  echo "$(el) s  GET / -> HTTP $code"
  T=$(token) && echo "$(el) s  connexion -> jeton obtenu"
  echo "$(el) s  GET /api/customers -> HTTP $(curl -s -o /dev/null -w '%{http_code}' "$API/customers" -H "Authorization: Bearer $T")"
} | tee "$out"
