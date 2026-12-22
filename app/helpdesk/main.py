import json
import logging
import os

from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import JSONResponse, RedirectResponse, StreamingResponse

from . import classification, extraction, suggestion
from .gateway import OpenAICompatibleGateway
from .ports import ModelUnavailable
from .report import TopicsReports
from .schemas import Classification, OrderData, PeriodInput, TicketInput, TopicsReport
from .tickets import JsonlTickets

logger = logging.getLogger(__name__)

app = FastAPI(title="Helpdesk")
gateway = OpenAICompatibleGateway(url=os.environ["GATEWAY_URL"], api_key=os.environ["GATEWAY_API_KEY"])
reports = TopicsReports(JsonlTickets(os.environ["TICKETS_FILE"]), gateway)

RETRY_AFTER = {"Retry-After": "5"}


@app.exception_handler(ModelUnavailable)
async def model_unavailable(request, error: ModelUnavailable):
    logger.warning("Sem modelo disponível: %s", error)
    return JSONResponse({"detail": "Nenhum modelo disponível no momento"}, status_code=503)


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/tickets/classification")
async def classify_ticket(ticket: TicketInput) -> Classification:
    return await classification.classify(ticket, gateway)


@app.post("/tickets/extraction")
async def extract_order_data(ticket: TicketInput) -> OrderData:
    return await extraction.extract(ticket, gateway)


@app.post("/tickets/reply-suggestion")
async def suggest_reply(ticket: TicketInput) -> StreamingResponse:
    chunks = suggestion.suggest(ticket, gateway)
    # Até o primeiro trecho o status ainda não foi enviado: uma falha aqui vira 503.
    first = await anext(chunks, "")

    async def events():
        yield sse({"chunk": first})
        try:
            async for chunk in chunks:
                yield sse({"chunk": chunk})
        except ModelUnavailable as error:
            logger.warning("Sugestão interrompida: %s", error)
            yield sse({"ticket_id": ticket.ticket_id, "message": "A geração foi interrompida"}, event="error")
        else:
            yield sse({"ticket_id": ticket.ticket_id}, event="end")

    # Sem X-Accel-Buffering, o nginx da borda acumula os trechos e entrega em blocos.
    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def sse(data: dict, event: str | None = None) -> str:
    prefix = f"event: {event}\n" if event else ""
    return f"{prefix}data: {json.dumps(data, ensure_ascii=False)}\n\n"


@app.post("/reports/topics", status_code=202)
async def request_topics_report(period: PeriodInput, response: Response) -> dict:
    job_id = reports.request(period)
    response.headers.update({"Location": f"/reports/topics/status/{job_id}", **RETRY_AFTER})
    return {"state": "pending"}


@app.get("/reports/topics/status/{job_id}")
async def topics_report_status(job_id: str):
    job = reports.find(job_id)
    if job.state == "done":
        return RedirectResponse(f"/reports/topics/{job_id}", status_code=303)
    if job.state == "failed":
        return {"state": "failed", "reason": job.reason}
    return JSONResponse({"state": job.state, "progress": f"{job.processed}/{job.total}"}, headers=RETRY_AFTER)


@app.get("/reports/topics/{job_id}")
async def topics_report(job_id: str) -> TopicsReport:
    report = reports.find(job_id).report
    if report is None:
        raise HTTPException(status_code=404, detail="O relatório ainda não está pronto")
    return report
