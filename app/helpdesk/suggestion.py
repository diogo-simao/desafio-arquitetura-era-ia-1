from .ports import ModelGateway
from .schemas import ReplySuggestion, TicketInput

CAPABILITY = "reply-suggestion"


def suggest(ticket: TicketInput, gateway: ModelGateway) -> ReplySuggestion:
    text = gateway.complete(CAPABILITY, "suggest", ticket.text)
    return ReplySuggestion(ticket_id=ticket.ticket_id, suggestion=text)
