"""Cria ou atualiza as chaves virtuais de keys.yaml e avisa o healthcheck quando termina."""

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

import yaml

GATEWAY = "http://127.0.0.1:4000"


def call(path: str, body: dict | None = None) -> int:
    request = urllib.request.Request(
        GATEWAY + path, json.dumps(body).encode() if body else None,
        {"Authorization": f"Bearer {os.environ['GATEWAY_MASTER_KEY']}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code
    except OSError:
        return 0   # o gateway ainda está subindo


while call("/health/readiness") != 200:
    time.sleep(1)

for spec in yaml.safe_load(Path(__file__).with_name("keys.yaml").read_text(encoding="utf-8")):
    body = {"key": os.environ[spec.pop("env")], **spec}
    exists = call(f"/key/info?key={body['key']}") == 200
    status = call("/key/update" if exists else "/key/generate", body)
    if status != 200:
        raise SystemExit(f"Não foi possível gravar a chave {body['key_alias']}: status {status}")
    print(f"Chave {body['key_alias']} {'atualizada' if exists else 'criada'}", flush=True)

Path("/tmp/keys-ready").touch()
