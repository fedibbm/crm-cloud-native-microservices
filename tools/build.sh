#!/usr/bin/env bash
# Construit les 10 images du CRM et les charge dans le cluster kind « crm ».
# La version de chaque image vient de tools/gen_k8s.py (VERSIONS, sinon VERSION).
set -euo pipefail
cd "$(dirname "$0")/.."
ver() { python3 -c "import sys; sys.path.insert(0, 'tools'); import gen_k8s as g; print(g.VERSIONS.get('$1', g.VERSION))"; }

(cd services && mvn -q -DskipTests package)
imgs=()
for s in customer-service deal-service product-service invoice-service auth-service api-gateway \
         activity-service notification-service web-ui control-service; do
  tag="crm/$s:$(ver "$s")"
  docker build -q -t "$tag" "services/$s" >/dev/null
  echo "image $tag"
  imgs+=("$tag")
done
kind load docker-image --name crm "${imgs[@]}"
