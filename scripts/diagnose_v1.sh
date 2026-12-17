#!/usr/bin/env bash
# Reproduz as quatro dores da v1 pela borda e guarda o que foi observado.
# Roda sobre a tag v1-coupled:  ./scripts/diagnose_v1.sh docs/evidence/v1 [dor1 dor2 dor3 dor4]
set -uo pipefail
cd "$(dirname "$0")/.."
[ -f .env ] && { set -a; . ./.env; set +a; }
out="${1:?Uso: diagnose_v1.sh <pasta de saída>}"; mkdir -p "$out"; shift
edge="http://localhost:${EDGE_PORT:-8000}"; admin="http://localhost:${PROVIDER_PORT:-8090}/admin"
ticket='{"ticket_id": "TK-00042", "text": "Meu pedido #481516 não chegou e já passou do prazo, urgente"}'

reset() { curl -s -X POST "$admin/reset" >/dev/null; }
fail()  { curl -s -X POST "$admin/failures" -H 'Content-Type: application/json' -d "$1" >/dev/null; }
post()  { curl -s -o "$out/.body" -X POST "$edge$1" -H 'Content-Type: application/json' -d "$2" \
            -w 'status=%{http_code} primeiro_byte=%{time_starttransfer}s total=%{time_total}s\n'; }
calls() { curl -s "$admin/calls?last=5000"; }
count() { calls | python3 -c 'import json,sys; c=json.load(sys.stdin); d=[x for x in c if x["duration_ms"] is not None]
print(len(c), len(d), sum(x["input_tokens"] or 0 for x in c), sum(x["output_tokens"] or 0 for x in c), sep=",")'; }
# Encerra o que ficou pendurado na aplicação antes do próximo cenário.
clean() { docker compose restart app >/dev/null 2>&1; docker compose up -d --wait >/dev/null 2>&1; reset; }

dor1() {  # o relatório do mês não chega, e a conta continua
  reset; start=$(date +%s)
  echo "segundos,chamadas_recebidas,chamadas_concluidas,tokens_entrada,tokens_saida" > "$out/dor1-depois-do-504.csv"
  post /reports/topics '{"start": "2026-08-01", "end": "2026-08-31"}' | tee "$out/dor1.txt"
  head -c 200 "$out/.body" >> "$out/dor1.txt"
  previous=""
  for _ in $(seq 1 30); do
    now="$(count)"; echo "$(( $(date +%s) - start )),$now" | tee -a "$out/dor1-depois-do-504.csv"
    [ "$now" = "$previous" ] && break
    previous="$now"; sleep 20
  done
  calls > "$out/dor1-calls.json"
}
dor2() {  # o atendente espera sem ver nada
  reset; for n in 1 2 3; do post /tickets/reply-suggestion "$ticket"; done | tee "$out/dor2.txt"
  calls > "$out/dor2-calls.json"
}
all4() {
  echo -n "F1 "; post /tickets/classification "$ticket"
  echo -n "F2 "; post /tickets/reply-suggestion "$ticket"
  echo -n "F3 "; post /reports/topics '{"start": "2026-08-01", "end": "2026-08-01"}'
  echo -n "F4 "; post /tickets/extraction "$ticket"
}
dor3() {  # um provider fora do ar para metade do helpdesk
  for provider in anthropic openai; do
    reset; fail "{\"provider\": \"$provider\", \"mode\": \"error_500\"}"
    echo "== $provider em error_500"; all4; calls > "$out/dor3-$provider-500-calls.json"
  done 2>&1 | tee "$out/dor3.txt"
  reset; fail '{"provider": "openai", "mode": "timeout"}'
  { echo "== openai em timeout"; echo -n "F1 "; post /tickets/classification "$ticket"; } | tee -a "$out/dor3.txt"
  calls > "$out/dor3-openai-timeout-calls.json"
  docker compose exec -T app python -c 'import openai, anthropic
for sdk in (openai, anthropic): print(sdk.__name__, sdk.__version__, "timeout:", sdk.DEFAULT_TIMEOUT, "retries:", sdk.DEFAULT_MAX_RETRIES)' | tee "$out/dor3-sdk-defaults.txt"
  clean
}
dor4() {  # trocar o modelo exige mudar código e reconstruir
  # A borda guarda o IP do app por 10 s; sem esperar, a chamada depois da recriação nem chega nele.
  model() { sleep 11; reset; post /tickets/classification "$ticket" | cut -d" " -f1 | tr '\n' ' '; curl -s "$admin/calls?last=1" | python3 -c 'import json,sys; print(json.load(sys.stdin)[0]["model"])'; }
  {
    echo "modelo antes: $(model)"
    sed -i 's/^CLASSIFICATION_MODEL = .*/CLASSIFICATION_MODEL = "gpt-fake-mini"/' app/helpdesk/config.py
    git diff --stat -- app/
    docker compose restart app >/dev/null 2>&1; docker compose up -d --wait --no-build >/dev/null 2>&1
    echo "código alterado e app reiniciado, sem build: $(model)"
    start=$(date +%s%N); docker compose up -d --build --force-recreate --wait app > "$out/.build" 2>&1 || cat
    echo "depois do rebuild e da recriação do app ($(( ($(date +%s%N) - start) / 1000000 )) ms): $(model)"
    git checkout -q -- app/helpdesk/config.py; docker compose up -d --build --force-recreate --wait app >/dev/null 2>&1
    echo "alteração desfeita: $(model); diferenças em app/: $(git status --porcelain app/ | wc -l)"
  } 2>&1 | tee "$out/dor4.txt"
}
[ $# -gt 0 ] || set -- dor1 dor2 dor3 dor4
for pain in "$@"; do echo "### $pain"; $pain; done
reset; rm -f "$out/.body"
