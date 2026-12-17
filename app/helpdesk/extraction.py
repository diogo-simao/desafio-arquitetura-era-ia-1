import json
import re

from fastapi import HTTPException

from .ports import ModelGateway
from .schemas import OrderData, TicketInput

CAPABILITY = "order-extraction"
DEADLINE = 12   # segundos; nenhuma feature síncrona pode passar de 15 s
ORDER_FORMAT = re.compile(r"^#\d{6}$")


async def extract(ticket: TicketInput, gateway: ModelGateway) -> OrderData:
    data = json.loads(await gateway.complete(CAPABILITY, "extract", ticket.text, DEADLINE))
    order_number = data.get("order_number")
    if order_number is not None and not ORDER_FORMAT.match(order_number):
        raise HTTPException(status_code=502, detail="Número de pedido em formato inválido")
    return OrderData(ticket_id=ticket.ticket_id, order_number=order_number, product=data.get("product"))
