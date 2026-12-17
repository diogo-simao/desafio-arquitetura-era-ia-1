import json

from fastapi import HTTPException

from . import config
from .ports import ModelGateway
from .schemas import Classification, TicketInput

CATEGORIES = {"delivery", "payment", "exchange_return", "product_defect", "other"}
PRIORITIES = {"low", "medium", "high"}


def classify(ticket: TicketInput, gateway: ModelGateway) -> Classification:
    data = json.loads(gateway.complete(config.CLASSIFICATION_CAPABILITY, "classify", ticket.text))
    if data.get("category") not in CATEGORIES or data.get("priority") not in PRIORITIES:
        raise HTTPException(status_code=502, detail="Classificação fora dos valores permitidos")
    return Classification(ticket_id=ticket.ticket_id, **data)
