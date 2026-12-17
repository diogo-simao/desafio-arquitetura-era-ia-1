"""Apoio dos testes de comportamento: provocam falhas no provider e observam pela borda."""

import json
import os
import time
from dataclasses import dataclass, field

import httpx
import pytest

EDGE_URL = os.environ.get("EDGE_URL", "http://localhost:8000")
PROVIDER_URL = os.environ.get("PROVIDER_URL", "http://localhost:8090")
GATEWAY_URL = os.environ.get("GATEWAY_URL", "http://localhost:4000")
TEXT = "Meu pedido #481516 não chegou e já passou do prazo, urgente"
TICKET = {"ticket_id": "TK-00042", "text": TEXT}


class Provider:
    """Os endpoints /admin do provider simulado."""

    def fail(self, provider: str, mode: str, model: str | None = None) -> None:
        body = {"provider": provider, "mode": mode, **({"model": model} if model else {})}
        httpx.post(f"{PROVIDER_URL}/admin/failures", json=body).raise_for_status()

    def fail_large(self, mode: str = "error_500") -> None:
        self.fail("openai", mode, "gpt-fake-large")
        self.fail("anthropic", mode, "claude-fake-large")

    def calls(self) -> list[dict]:
        """As chamadas recebidas desde o último reset, na ordem em que chegaram."""
        return httpx.get(f"{PROVIDER_URL}/admin/calls", params={"last": 5000}).json()[::-1]

    def attempts(self) -> list[tuple[str, int]]:
        return [(c["model"], c["status"]) for c in self.calls()]


@dataclass
class Stream:
    status: int
    headers: httpx.Headers
    events: list[tuple[str, dict]] = field(default_factory=list)   # (tipo, dados)
    first_chunk: float | None = None                               # segundos
    total: float = 0.0
    body: dict | None = None                                       # quando não é um stream

    @property
    def text(self) -> str:
        return "".join(data["chunk"] for kind, data in self.events if kind == "message")


class Helpdesk:
    """As quatro features, sempre pela borda."""

    def post(self, path: str, body: dict = TICKET) -> tuple[httpx.Response, float]:
        start = time.monotonic()
        response = httpx.post(f"{EDGE_URL}{path}", json=body, timeout=40)
        return response, time.monotonic() - start

    def get(self, path: str) -> httpx.Response:
        return httpx.get(f"{EDGE_URL}{path}", timeout=40)

    def suggest(self) -> Stream:
        start = time.monotonic()
        with httpx.stream("POST", f"{EDGE_URL}/tickets/reply-suggestion", json=TICKET, timeout=40) as response:
            result = Stream(response.status_code, response.headers)
            if not response.headers["content-type"].startswith("text/event-stream"):
                response.read()
                result.body = response.json()
            else:
                kind = "message"
                for line in response.iter_lines():
                    if line.startswith("event: "):
                        kind = line.removeprefix("event: ")
                    elif line.startswith("data: "):
                        result.first_chunk = result.first_chunk or time.monotonic() - start
                        result.events.append((kind, json.loads(line.removeprefix("data: "))))
                        kind = "message"
            result.total = time.monotonic() - start
        return result

    def wait_report(self, location: str, limit: float) -> tuple[httpx.Response, float]:
        """Consulta o status até a tarefa terminar, com sucesso (303) ou falha."""
        start = time.monotonic()
        while time.monotonic() - start < limit:
            response = self.get(location)
            assert response.status_code in (200, 303), response.text
            if response.status_code == 303 or response.json()["state"] == "failed":
                return response, time.monotonic() - start
            time.sleep(0.5)
        raise AssertionError(f"A tarefa não terminou em {limit} s: {response.text}")


@pytest.fixture
def provider():
    httpx.post(f"{PROVIDER_URL}/admin/reset").raise_for_status()
    yield Provider()
    httpx.post(f"{PROVIDER_URL}/admin/reset").raise_for_status()


@pytest.fixture
def helpdesk():
    return Helpdesk()


@pytest.fixture
def note(request):
    """Imprime o que foi medido, para o relatório do pytest (-rP) servir de evidência."""
    def write(**values):
        print(request.node.name, json.dumps(values, ensure_ascii=False, default=str))
    return write
