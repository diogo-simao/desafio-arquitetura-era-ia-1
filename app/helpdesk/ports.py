from typing import Protocol


class ModelGateway(Protocol):
    def complete(self, capability: str, task: str, content: str) -> str:
        """Pede a uma capacidade lógica que execute a tarefa e devolve o texto gerado."""
        ...
