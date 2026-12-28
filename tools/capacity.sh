#!/usr/bin/env bash
# Capacité de la machine : combien de pods customer-service tiennent réellement ?
# 1. ce que Kubernetes croit disponible (allocatable, requêtes déjà réservées) ;
# 2. ce que la machine a vraiment (mémoire disponible de l'hôte, kind partage la machine) ;
# 3. montée pas à pas du nombre de pods, arrêtée dès que la mémoire disponible de l'hôte
#    passe sous le seuil de sécurité, puis retour à la règle HPA normale.
# Usage : tools/capacity.sh [N max, 8 par défaut] [seuil Mo, 700 par défaut]
set -euo pipefail
cd "$(dirname "$0")/.."
. tools/lib.sh
NMAX=${1:-8}; FLOOR=${2:-700}
out=results/capacity.txt
avail() { awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo; }
restore() { k apply -f k8s/50-hpa.yaml >/dev/null; }
trap restore EXIT

{
  echo "# Capacité ($(date -Iseconds))"
  echo "machine : $(nproc) cœurs, $(awk '/MemTotal/ {print int($2/1024)}' /proc/meminfo) Mo de mémoire, $(avail) Mo disponibles"
  echo "nœud kind (vu par Kubernetes) : $(k get node -o jsonpath='{.items[0].status.allocatable.cpu}') cœurs, $(k get node -o jsonpath='{.items[0].status.allocatable.memory}') allouables"
  k describe node | sed -n '/Allocated resources/,/ephemeral/p' | sed -n '4,6p'
  echo "requêtes d'un pod customer-service : $(k -n crm get pod -l app=customer-service -o json | python3 -c '
import json, sys
p = json.load(sys.stdin)["items"][0]["spec"]["containers"]
cpu = sum(int(c["resources"]["requests"]["cpu"].rstrip("m")) for c in p)
mem = sum(int(c["resources"]["requests"]["memory"].rstrip("Mi")) for c in p)
print(f"{cpu}m de CPU, {mem} Mi de mémoire ({len(p)} conteneurs)")')"
  echo
  echo "N  prêts  démarrage  mémoire customer-service (somme)  mémoire disponible hôte"
  for n in $(seq 1 "$NMAX"); do
    a=$(avail)
    if [ "$a" -lt "$FLOOR" ]; then echo "arrêt avant $n pods : $a Mo disponibles < seuil $FLOOR Mo"; break; fi
    t0=$(now)
    k -n crm patch hpa customer-service --type=merge -p "{\"spec\":{\"minReplicas\":$n,\"maxReplicas\":$n}}" >/dev/null
    ok=0
    for _ in $(seq 120); do   # attendre que les n pods soient prêts (240 s au plus)
      [ "$(k -n crm get deploy customer-service -o jsonpath='{.status.readyReplicas}')" = "$n" ] && { ok=1; break; }
      sleep 2
    done
    if [ "$ok" = 0 ]; then
      echo "$n  pods non prêts après 240 s : $(k -n crm get pods -l app=customer-service --no-headers | awk '{print $3}' | sort | uniq -c | tr '\n' ' ')"
      break
    fi
    t=$(python3 -c "print(round($(now)-$t0,1))")
    sleep 20   # laisser la mémoire se stabiliser
    m=$(k top pod -n crm -l app=customer-service --containers --no-headers 2>/dev/null | awk '{s+=$4} END {print s}')
    echo "$n  $(k -n crm get deploy customer-service -o jsonpath='{.status.readyReplicas}')      ${t} s     ${m} Mi                            $(avail) Mo"
  done
} | tee "$out"
