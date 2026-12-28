#!/usr/bin/env bash
# Relève toutes les 5 s : heure, réplicas, réplicas prêts, CPU moyenne (% de la demande) de customer-service.
out=${1:-results/hpa.csv}
echo "t,replicas,ready,cpu_pct" > "$out"
start=$(date +%s)
while true; do
  s=$(kubectl -n crm get hpa customer-service -o jsonpath='{.status.currentReplicas},{.status.currentMetrics[0].resource.current.averageUtilization}' 2>/dev/null)
  r=$(kubectl -n crm get deploy customer-service -o jsonpath='{.status.readyReplicas}' 2>/dev/null)
  echo "$(( $(date +%s) - start )),${s%%,*},${r:-0},${s##*,}" >> "$out"
  sleep 5
done
