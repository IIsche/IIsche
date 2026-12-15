#!/usr/bin/env bash
# Смоук-тест IIsche: catalog → cart → offer → checkout → policy → coverage → claims
# Запуск: bash smoke.sh [SHOP] [AGENT] [FRONTEND] [EVIDENCE_DIR]
set -uo pipefail

SHOP="${1:-http://127.0.0.1:8000}"
AGENT="${2:-http://127.0.0.1:8001}"
FRONT="${3:-http://127.0.0.1:5173}"
EVID="${4:-/tmp/iische-smoke}"
PY="${PYTHON:-python3}"

mkdir -p "$EVID"
LOG="$EVID/smoke.log"
: > "$LOG"

# req NAME METHOD URL [DATA] [EXTRA_CURL_ARGS...]
# Тело ответа пишется в NAME.json, HTTP-код — в лог и на stdout.
req() {
  local name="$1" method="$2" url="$3" data="${4:-}"; shift 4 || true
  local code
  if [ -n "$data" ]; then
    code=$(curl -sS --max-time 90 -o "$EVID/$name.json" -w '%{http_code}' -X "$method" "$url" -H 'Content-Type: application/json' -d "$data" "$@" 2>&1)
  else
    code=$(curl -sS --max-time 90 -o "$EVID/$name.json" -w '%{http_code}' -X "$method" "$url" "$@" 2>&1)
  fi
  echo "$name -> HTTP $code" | tee -a "$LOG"
  echo "$code"
}

jget() { "$PY" -c "import sys,json;d=json.load(open(sys.argv[1]));print($2)" "$1"; }

step() { echo; echo "== $* ==" | tee -a "$LOG"; }

step "1. Health"
req 00-health-shop GET "$SHOP/api/v1/health"
req 00-health-agent GET "$AGENT/health"

step "2. Catalog"
req 01-catalog GET "$SHOP/api/v1/products"
PRODUCT_ID=$(jget "$EVID/01-catalog.json" "d['items'][0]['id']")
echo "PRODUCT_ID=$PRODUCT_ID" | tee -a "$LOG"

step "3. Cart + item"
req 02-cart POST "$SHOP/api/v1/carts" '{}'
CART_ID=$(jget "$EVID/02-cart.json" "d['cart']['id']")
echo "CART_ID=$CART_ID" | tee -a "$LOG"
req 03-cart-item POST "$SHOP/api/v1/carts/$CART_ID/items" "{\"product_id\":\"$PRODUCT_ID\",\"quantity\":1}"

step "4. Insurance offer"
req 04-offer POST "$SHOP/api/v1/carts/$CART_ID/insurance-offer" '{}'
OFFER_ID=$(jget "$EVID/04-offer.json" "d['offer']['id']")
PREMIUM=$(jget "$EVID/04-offer.json" "d['offer']['premium']")
echo "OFFER_ID=$OFFER_ID PREMIUM=$PREMIUM" | tee -a "$LOG"

step "5. Checkout"
IKEY="vds-smoke-$(date +%s)"
CHECKOUT_BODY="{\"cart_id\":\"$CART_ID\",\"offer_id\":\"$OFFER_ID\",\"insurance_decision\":\"accepted\",\"customer\":{\"name\":\"VDS Smoke\",\"contact\":\"smoke@vds.local\"}}"
req 05-checkout POST "$SHOP/api/v1/checkout" "$CHECKOUT_BODY" -H "Idempotency-Key: $IKEY"
ORDER_ID=$(jget "$EVID/05-checkout.json" "d['order']['id']")
POLICY_ID=$(jget "$EVID/05-checkout.json" "d['policy']['id']")
echo "ORDER_ID=$ORDER_ID POLICY_ID=$POLICY_ID" | tee -a "$LOG"

step "5a. Idempotent replay"
req 05b-checkout-replay POST "$SHOP/api/v1/checkout" "$CHECKOUT_BODY" -H "Idempotency-Key: $IKEY"
REPLAY_ORDER=$(jget "$EVID/05b-checkout-replay.json" "d['order']['id']")
if [ "$REPLAY_ORDER" = "$ORDER_ID" ]; then echo "IDEMPOTENCY OK" | tee -a "$LOG"; else echo "IDEMPOTENCY MISMATCH" | tee -a "$LOG"; fi

step "6. Policy"
req 06-policy GET "$SHOP/api/v1/policies/$POLICY_ID"

step "7. Coverage via Shop API (agent/LLM path)"
req 07-coverage GET "$SHOP/api/v1/products/$PRODUCT_ID/coverage" "" --max-time 120 || true

step "8. Agent API direct"
FIXTURE='/opt/iische/tests/fixtures/explain-coverage.json'
if [ -f "$FIXTURE" ]; then
  code=$(curl -sS --max-time 90 -o "$EVID/08-agent-check.json" -w '%{http_code}' -X POST "$AGENT/check-coverage" -H 'Content-Type: application/json' -d @"$FIXTURE" 2>&1)
  echo "08-agent-check -> HTTP $code" | tee -a "$LOG"
else
  echo "fixture $FIXTURE not found, skip" | tee -a "$LOG"
fi

step "9. Claims: payout (FALL)"
req 09-claim-payout POST "$SHOP/api/v1/demo/claim" "{\"order_id\":\"$ORDER_ID\",\"risk_code\":\"FALL\",\"damage_amount\":\"10000.00\",\"description\":\"smoke drop\"}"

step "10. Claims: denial (THEFT_STREET)"
req 10-claim-denial POST "$SHOP/api/v1/demo/claim" "{\"order_id\":\"$ORDER_ID\",\"risk_code\":\"THEFT_STREET\",\"damage_amount\":\"50000.00\",\"description\":\"smoke street theft\"}"

step "11. Frontend + proxy"
code=$(curl -sS -o /dev/null -w '%{http_code}' "$FRONT/")
echo "frontend / -> HTTP $code" | tee -a "$LOG"
req 11-frontend-proxy GET "$FRONT/api/v1/products" "" || true

echo; echo "SMOKE DONE. Evidence: $EVID"
