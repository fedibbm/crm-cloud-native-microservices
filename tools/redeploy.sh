#!/usr/bin/env bash
# Reconstruit l'image d'un service et la redéploie sur le cluster kind « crm ».
# Usage : tools/redeploy.sh web-ui   (pour un service Java, lancer d'abord mvn package)
# Pour une nouvelle version : changer VERSIONS dans tools/gen_k8s.py, relancer le générateur,
# puis ce script ; kubectl apply déclenche une mise à jour progressive (tools/test_rollout.sh).
set -euo pipefail
cd "$(dirname "$0")/.."
s=$1
v=$(python3 -c "import sys; sys.path.insert(0, 'tools'); import gen_k8s as g; print(g.VERSIONS.get('$s', g.VERSION))")
tag="crm/$s:$v"
docker build -q -t "$tag" "services/$s" >/dev/null
kind load docker-image --name crm "$tag" >/dev/null
f=$(ls k8s/3?-"$s".yaml)
if kubectl --context kind-crm -n crm get deploy "$s" -o jsonpath='{.spec.template.spec.containers[0].image}' | grep -qx "$tag"; then
  kubectl --context kind-crm -n crm rollout restart deploy/"$s" >/dev/null   # même version : image reconstruite
else
  kubectl --context kind-crm apply -f "$f" >/dev/null                         # nouvelle version
fi
kubectl --context kind-crm -n crm rollout status deploy/"$s" --timeout=300s
