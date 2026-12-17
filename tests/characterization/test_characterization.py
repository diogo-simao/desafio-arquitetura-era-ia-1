"""Testes de caracterização, atualizados para o contrato da main.

Os snapshots são os mesmos gravados da v1-coupled: o resultado de cada feature não mudou, só a
forma de entrega. A F2 chega em trechos e a F3 fica pronta depois; aqui os dois são remontados
antes da comparação. O contrato de cada modo é testado em tests/behavior/.
"""

import json
import os
import time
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


def result_of(response: httpx.Response) -> tuple[int, dict]:
    """O resultado final da feature, qualquer que seja o modo de entrega."""
    if response.headers.get("content-type", "").startswith("text/event-stream"):
        events = [json.loads(line.removeprefix("data: ")) for line in response.text.splitlines()
                  if line.startswith("data: ")]
        return 200, {**events[-1], "suggestion": "".join(e["chunk"] for e in events[:-1])}
    if response.status_code == 202:
        for _ in range(60):
            status = httpx.get(f"{EDGE_URL}{response.headers['location']}")
            if status.status_code == 303:
                report = httpx.get(f"{EDGE_URL}{status.headers['location']}")
                return report.status_code, report.json()
            assert status.json()["state"] in ("pending", "running"), status.text
            time.sleep(1)
        raise AssertionError("O relatório não terminou em 60 s")
    return response.status_code, response.json()


@pytest.mark.parametrize("name", CASES)
def test_same_result_as_v1(name):
    path, body = CASES[name]
    response = httpx.post(f"{EDGE_URL}{path}", json=body, timeout=60)
    snapshot = json.loads((SNAPSHOTS / f"{name}.json").read_text(encoding="utf-8"))
    assert result_of(response) == (snapshot["status"], snapshot["body"])


def test_health():
    response = httpx.get(f"{EDGE_URL}/health")
    assert (response.status_code, response.json()) == (200, {"status": "ok"})
