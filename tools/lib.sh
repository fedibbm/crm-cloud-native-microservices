# Fonctions communes aux scripts d'administration (à charger avec « . tools/lib.sh »).
# Le contexte est fixé sur le cluster du projet pour ne jamais agir sur un autre cluster.
KCTX=${KCTX:-kind-crm}
API=${API:-http://localhost:8088/api}

k() { kubectl --context "$KCTX" "$@"; }

# Jeton JWT du compte administrateur, lu depuis .env. Le jeton n'est jamais affiché.
token() {
  local u p
  u=$(grep '^ADMIN_USER=' .env | cut -d= -f2-)
  p=$(grep '^ADMIN_PASSWORD=' .env | cut -d= -f2-)
  curl -s -X POST "$API/auth/login" -H 'Content-Type: application/json' \
       -d "{\"username\":\"$u\",\"password\":\"$p\"}" \
    | python3 -c 'import sys, json; print(json.load(sys.stdin)["accessToken"])'
}

# Horodatage en secondes avec décimales.
now() { date +%s.%N; }
