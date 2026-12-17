"""Testes de caracterização: fixam o que o helpdesk responde hoje, pela borda.

Cada caso compara status, tipo do conteúdo e corpo inteiro com o snapshot gravado da
aplicação recebida. UPDATE_SNAPSHOTS=1 regrava os snapshots em vez de comparar.
"""

import json
import os
from pathlib import Path

import httpx
import pytest

from cases import CASES

EDGE_URL = os.environ.get("EDGE_URL", "http://localhost:8000")
PROVIDER_URL = os.environ.get("PROVIDER_URL", "http://localhost:8090")
SNAPSHOTS = Path(__file__).parent / "snapshots"


@pytest.fixture(scope="session", autouse=True)
def provider_in_normal_mode():
    httpx.post(f"{PROVIDER_URL}/admin/reset").raise_for_status()


@pytest.mark.parametrize("name", CASES)
def test_observed_behavior(name):
    path, body = CASES[name]
    response = httpx.post(f"{EDGE_URL}{path}", json=body, timeout=60)
    observed = {
        "status": response.status_code,
        "content_type": response.headers.get("content-type"),
        "body": response.json(),
    }

    snapshot = SNAPSHOTS / f"{name}.json"
    if os.environ.get("UPDATE_SNAPSHOTS"):
        snapshot.write_text(json.dumps(observed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    assert observed == json.loads(snapshot.read_text(encoding="utf-8"))


def test_health():
    response = httpx.get(f"{EDGE_URL}/health")
    assert (response.status_code, response.json()) == (200, {"status": "ok"})
