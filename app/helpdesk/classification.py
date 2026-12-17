import json

from fastapi import HTTPException

from .ports import ModelGateway
from .schemas import Classification, TicketInput

CAPABILITY = "ticket-classification"
DEADLINE = 12   # segundos; nenhuma feature síncrona pode passar de 15 s
CATEGORIES = {"delivery", "payment", "exchange_return", "product_defect", "other"}
PRIORITIES = {"low", "medium", "high"}


async def classify(ticket: TicketInput, gateway: ModelGateway) -> Classification:
    data = json.loads(await gateway.complete(CAPABILITY, "classify", ticket.text, DEADLINE))
    if data.get("category") not in CATEGORIES or data.get("priority") not in PRIORITIES:
        raise HTTPException(status_code=502, detail="Classificação fora dos valores permitidos")
    return Classification(ticket_id=ticket.ticket_id, **data)
