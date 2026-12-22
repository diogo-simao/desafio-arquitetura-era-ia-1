#!/usr/bin/env bash
# Roda uma suíte contra o compose que já está no ar, dentro de um container na mesma rede.
#   ./tests/run.sh characterization
#   ./tests/run.sh behavior
set -euo pipefail
cd "$(dirname "$0")/.."
suite="${1:?Uso: ./tests/run.sh <suíte> [opções do pytest]}"; shift
edge="$(docker compose ps -q edge)"
[ -n "$edge" ] || { echo "O compose não está no ar. Rode: docker compose up -d --build --wait" >&2; exit 1; }
network="$(docker inspect -f '{{range $name, $_ := .NetworkSettings.Networks}}{{$name}}{{end}}' "$edge")"
docker run --rm --memory 256m --network "$network" \
  -e EDGE_URL=http://edge -e PROVIDER_URL=http://provider-fake:8090 -e GATEWAY_URL=http://gateway:4000 \
  --env-file .env \
  -e PYTHONDONTWRITEBYTECODE=1 -e PIP_ROOT_USER_ACTION=ignore -e PIP_DISABLE_PIP_VERSION_CHECK=1 \
  -v "$PWD/tests:/tests" -w /tests python:3.12-slim \
  sh -c 'pip install -q -r requirements.txt && exec pytest -p no:cacheprovider "$@"' pytest "$suite" "$@"
