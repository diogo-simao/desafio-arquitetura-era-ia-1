from collections.abc import AsyncIterator

from .ports import ModelGateway
from .schemas import TicketInput

CAPABILITY = "reply-suggestion"
DEADLINE = 12   # segundos por trecho


def suggest(ticket: TicketInput, gateway: ModelGateway) -> AsyncIterator[str]:
    return gateway.stream(CAPABILITY, "suggest", ticket.text, DEADLINE)
