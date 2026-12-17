"""As requisições que caracterizam o helpdesk. A resposta observada de cada uma fica em snapshots/."""

CLASSIFICATION = "/tickets/classification"
SUGGESTION = "/tickets/reply-suggestion"
EXTRACTION = "/tickets/extraction"
REPORT = "/reports/topics"


def ticket(text: str, ticket_id: str = "TK-00042") -> dict:
    return {"ticket_id": ticket_id, "text": text}


CASES = {
    # F1
    "f1-delivery-high": (CLASSIFICATION, ticket("Meu pedido #481516 não chegou e já passou do prazo, urgente")),
    "f1-payment-high": (CLASSIFICATION, ticket("Fui cobrado duas vezes no cartão pelo pedido #605065")),
    "f1-exchange-low": (CLASSIFICATION, ticket("Gostaria de saber como faço para devolver a calça jeans")),
    "f1-defect-medium": (CLASSIFICATION, ticket("A cafeteira elétrica parou de funcionar na primeira semana")),
    "f1-other-medium": (CLASSIFICATION, ticket("Vocês têm loja física na minha cidade?")),
    "f1-erro-sem-texto": (CLASSIFICATION, {"ticket_id": "TK-00042"}),
    "f1-erro-texto-vazio": (CLASSIFICATION, ticket("")),
    # F2
    "f2-delivery": (SUGGESTION, ticket("Meu pedido #481516 não chegou e já passou do prazo, urgente")),
    "f2-payment": (SUGGESTION, ticket("Paguei o boleto do pedido #605065 e ele não foi reconhecido")),
    "f2-erro-texto-vazio": (SUGGESTION, ticket("")),
    # F3: o dia 3 tem 169 tickets, ou seja, dois lotes cujos resultados são somados
    "f3-dois-lotes": (REPORT, {"start": "2026-08-03", "end": "2026-08-03"}),
    "f3-periodo-sem-tickets": (REPORT, {"start": "2025-01-01", "end": "2025-01-31"}),
    "f3-erro-periodo-invertido": (REPORT, {"start": "2026-08-31", "end": "2026-08-01"}),
    "f3-erro-data-invalida": (REPORT, {"start": "2026-08-99", "end": "2026-08-31"}),
    # F4: na segunda, a nota fiscal aparece antes do número do pedido
    "f4-pedido-e-produto": (EXTRACTION, ticket("Quero trocar a jaqueta corta-vento do pedido #605065")),
    "f4-nota-antes-do-pedido": (EXTRACTION, ticket("Nota fiscal 530720. O smartwatch do pedido #117367 veio quebrado")),
    "f4-sem-pedido": (EXTRACTION, ticket("Quero devolver o mouse sem fio que comprei")),
    "f4-sem-dados": (EXTRACTION, ticket("Vocês têm loja física na minha cidade?")),
    "f4-erro-sem-ticket-id": (EXTRACTION, {"text": "Quero trocar o pedido #605065"}),
}
