"""Orçamento e limite de requisições: a recusa acontece antes do provider (docs/adr/0006)."""

import os
import time

import httpx
import pytest

from conftest import GATEWAY_URL, TEXT

KEYS = {name: os.environ[name] for name in ("DEMO_BUDGET_KEY", "DEMO_RATE_LIMIT_KEY", "HELPDESK_GATEWAY_KEY")}


def classify(key: str, model: str = "ticket-classification") -> httpx.Response:
    return httpx.post(f"{GATEWAY_URL}/v1/chat/completions", headers={"Authorization": f"Bearer {key}"}, timeout=30,
                      json={"model": model, "messages": [{"role": "user", "content": f"TASK: classify\n{TEXT}"}]})


def refused_after(key: str, attempts: int, provider) -> httpx.Response:
    for _ in range(attempts):
        before = len(provider.calls())
        response = classify(key)
        if response.status_code != 200:
            assert len(provider.calls()) == before   # a recusada não chegou ao provider
            return response
    raise AssertionError(f"Nenhuma das {attempts} requisições foi recusada")


def test_budget_refuses_before_the_provider(provider, note):
    refused = refused_after(KEYS["DEMO_BUDGET_KEY"], 3, provider)
    note(status=refused.status_code, body=refused.json(), calls=len(provider.calls()))
    assert "budget" in refused.text.lower()


def test_rate_limit_refuses_before_the_provider(provider, note):
    time.sleep(60 - time.time() % 60 + 1)   # começa numa janela de um minuto nova
    refused = refused_after(KEYS["DEMO_RATE_LIMIT_KEY"], 3, provider)
    note(status=refused.status_code, body=refused.json(), calls=len(provider.calls()))
    assert refused.status_code == 429
    assert len(provider.calls()) == 2


@pytest.mark.parametrize("model", ["ticket-classification.mini", "gpt-fake-large"])
def test_application_key_only_reaches_its_capabilities(provider, note, model):
    refused = classify(KEYS["HELPDESK_GATEWAY_KEY"], model)
    note(status=refused.status_code)
    assert refused.status_code in (400, 401, 403)
    assert provider.calls() == []
