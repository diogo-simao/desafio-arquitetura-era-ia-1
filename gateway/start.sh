#!/bin/sh
# Sobe o LiteLLM e, assim que ele responde, cria as chaves virtuais.
rm -f /tmp/keys-ready
python /etc/gateway/create_keys.py &
exec docker/prod_entrypoint.sh --config /etc/gateway/config.yaml --port 4000
