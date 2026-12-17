import os

from fastapi import FastAPI

from . import classification, extraction, report, suggestion
from .gateway import OpenAICompatibleGateway
from .schemas import (Classification, OrderData, PeriodInput, ReplySuggestion, TicketInput,
                      TopicsReport)
from .tickets import JsonlTickets

app = FastAPI(title="Helpdesk")
gateway = OpenAICompatibleGateway(url=os.environ["GATEWAY_URL"], api_key=os.environ["GATEWAY_API_KEY"])
tickets = JsonlTickets(os.environ["TICKETS_FILE"])


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/tickets/classification")
def classify_ticket(ticket: TicketInput) -> Classification:
    return classification.classify(ticket, gateway)


@app.post("/tickets/reply-suggestion")
def suggest_reply(ticket: TicketInput) -> ReplySuggestion:
    return suggestion.suggest(ticket, gateway)


@app.post("/tickets/extraction")
def extract_order_data(ticket: TicketInput) -> OrderData:
    return extraction.extract(ticket, gateway)


@app.post("/reports/topics")
def topics_report(period: PeriodInput) -> TopicsReport:
    return report.topics(period, tickets, gateway)
