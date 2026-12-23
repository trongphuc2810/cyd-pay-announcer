#!/usr/bin/env bash
# Kiem tra 7 ca xac thuc webhook (chay tu may co the goi hook_app).
#
#   BASE=http://127.0.0.1:9151 TOKEN=<hook_token> SECRET=<hmac secret> APIKEY=<api key> \
#     bash tools/selftest_auth.sh
#
# Khong can chuyen tien that: payload dung transferType="out" nen khong kich hoat loa.
set -u
BASE="${BASE:-http://127.0.0.1:9151}"
TOKEN="${TOKEN:?thieu TOKEN (hook_token trong config.json)}"
SECRET="${SECRET:-}"
APIKEY="${APIKEY:-}"
URL="$BASE/pay/hook-$TOKEN"
BODY='{"id":0,"gateway":"TEST","transferType":"out","transferAmount":10000,"content":"selftest"}'

pass=0; fail=0
check() { # ten | ma mong doi | ma thuc te
  if [ "$2" = "$3" ]; then printf '  OK   %-28s (%s)\n' "$1" "$3"; pass=$((pass+1));
  else printf '  FAIL %-28s (mong %s, nhan %s)\n' "$1" "$2" "$3"; fail=$((fail+1)); fi
}

post() { curl -s -o /dev/null -w '%{http_code}' -XPOST "$URL" -H 'Content-Type: application/json' "$@" -d "$BODY"; }

if [ -n "$SECRET" ]; then
  TS=$(date +%s)
  SIG=$(printf '%s.%s' "$TS" "$BODY" | openssl dgst -sha256 -hmac "$SECRET" -r | cut -d' ' -f1)
  check "hmac dung"          200 "$(post -H "X-SePay-Signature: sha256=$SIG" -H "X-SePay-Timestamp: $TS")"
  check "hmac sai"           401 "$(post -H "X-SePay-Signature: sha256=deadbeef" -H "X-SePay-Timestamp: $TS")"
  OLD=$(( TS - 900 ))
  SIGOLD=$(printf '%s.%s' "$OLD" "$BODY" | openssl dgst -sha256 -hmac "$SECRET" -r | cut -d' ' -f1)
  check "hmac qua cu (replay)" 401 "$(post -H "X-SePay-Signature: sha256=$SIGOLD" -H "X-SePay-Timestamp: $OLD")"
fi

if [ -n "$APIKEY" ]; then
  check "api key dung"       200 "$(post -H "Authorization: Apikey $APIKEY")"
  check "api key sai"        401 "$(post -H "Authorization: Apikey wrong")"
fi

check "khong header"         401 "$(post)"
check "token sai"            404 "$(curl -s -o /dev/null -w '%{http_code}' -XPOST "$BASE/pay/hook-00000000000000000000000000000000" -H 'Content-Type: application/json' -d "$BODY")"

echo "-----"
echo "pass=$pass fail=$fail"
[ "$fail" -eq 0 ]
