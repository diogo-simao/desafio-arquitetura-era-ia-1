from datetime import date
from typing import Protocol


class ModelGateway(Protocol):
    def complete(self, capability: str, task: str, content: str) -> str:
        """Pede a uma capacidade lógica que execute a tarefa e devolve o texto gerado."""
        ...


class TicketSource(Protocol):
    def in_period(self, start: date, end: date) -> list[dict]:
        """Os tickets abertos entre as duas datas, inclusive."""
        ...
