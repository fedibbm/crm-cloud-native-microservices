#!/usr/bin/env bash
# Exploitation courante d'un microservice du CRM.
#   tools/svc.sh status                 état de tous les services (pods prêts, version, redémarrages)
#   tools/svc.sh stop    deal-service   arrêt (0 pod) ; les événements qui lui sont destinés attendent dans Kafka
#   tools/svc.sh start   deal-service   démarrage (1 pod, ou le minimum de l'HPA) et attente de la disponibilité
#   tools/svc.sh restart deal-service   redémarrage progressif, sans interruption (nouveau pod prêt avant l'arrêt de l'ancien)
#   tools/svc.sh logs    deal-service   50 dernières lignes du journal de l'application
#   tools/svc.sh certs                  expiration des certificats mTLS de chaque pod (après une veille,
#                                       un certificat expiré se répare avec tools/renew_mesh.sh)
set -euo pipefail
cd "$(dirname "$0")/.."
. tools/lib.sh
action=${1:-status}; s=${2:-}
need() { [ -n "$s" ] || { echo "Précisez le service, par exemple : tools/svc.sh $action deal-service" >&2; exit 2; }; }
t0=$(now)
took() { python3 -c "print(f'{$(now)-$t0:.1f} s')"; }

case "$action" in
  status)
    k -n crm get deploy -o custom-columns='SERVICE:.metadata.name,PRÊTS:.status.readyReplicas,VOULUS:.spec.replicas,IMAGE:.spec.template.spec.containers[0].image'
    echo; k -n crm get pods -o custom-columns='POD:.metadata.name,CONTENEURS:.status.containerStatuses[*].ready,REDÉMARRAGES:.status.containerStatuses[0].restartCount'
    ;;
  stop)
    need; k -n crm scale deploy/"$s" --replicas=0 >/dev/null
    k -n crm wait --for=delete pod -l app="$s" --timeout=120s >/dev/null 2>&1 || true
    echo "$s arrêté en $(took)" ;;
  start)
    need; n=$(k -n crm get hpa "$s" -o jsonpath='{.spec.minReplicas}' 2>/dev/null || true)
    k -n crm scale deploy/"$s" --replicas="${n:-1}" >/dev/null
    k -n crm rollout status deploy/"$s" --timeout=300s >/dev/null
    echo "$s démarré ($( k -n crm get deploy "$s" -o jsonpath='{.status.readyReplicas}') pod prêt) en $(took)" ;;
  restart)
    need; k -n crm rollout restart deploy/"$s" >/dev/null
    k -n crm rollout status deploy/"$s" --timeout=300s >/dev/null
    echo "$s redémarré en $(took)" ;;
  logs)
    need; k -n crm logs deploy/"$s" -c "$s" --tail=50 ;;
  certs)
    for d in $(k -n crm get deploy -o jsonpath='{.items[*].metadata.name}') "istio-ingressgateway -n istio-system"; do
      set -- $d
      ns=crm; [ "${2:-}" = "-n" ] && ns=$3
      istioctl --context "$KCTX" proxy-config secret deploy/"$1" -n "$ns" 2>/dev/null \
        | awk -v s="$1" '$1=="default" {printf "%-22s valide=%-5s expire le %s\n", s, $5, $7}'
    done ;;
  *) echo "Action inconnue : $action (status, stop, start, restart, logs, certs)" >&2; exit 2 ;;
esac
