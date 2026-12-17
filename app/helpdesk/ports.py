from collections.abc import AsyncIterator
from datetime import date
from typing import Protocol


class ModelUnavailable(Exception):
    """Nenhum modelo aceito pela capacidade respondeu dentro do prazo."""


class ModelGateway(Protocol):
    async def complete(self, capability: str, task: str, content: str, deadline: float) -> str:
        """O texto gerado, inteiro. `deadline` limita a espera total, em segundos."""
        ...

    def stream(self, capability: str, task: str, content: str, deadline: float) -> AsyncIterator[str]:
        """O texto gerado, trecho a trecho. `deadline` limita a espera por cada trecho, em segundos."""
        ...


class TicketSource(Protocol):
    def in_period(self, start: date, end: date) -> list[dict]:
        """Os tickets abertos entre as duas datas, inclusive."""
        ...
