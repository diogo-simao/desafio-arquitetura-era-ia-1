import asyncio
import json
import logging
from dataclasses import dataclass
from uuid import uuid4

from fastapi import HTTPException

from .ports import ModelGateway, ModelUnavailable, TicketSource
from .schemas import PeriodInput, Topic, TopicsReport

CAPABILITY = "topics-report"
TICKETS_PER_CALL = 150
PARALLEL_CALLS = 4
DEADLINE = 50   # segundos por lote; a tarefa precisa chegar a "failed" em até 60 s

logger = logging.getLogger(__name__)


@dataclass
class Job:
    period: PeriodInput
    state: str = "pending"   # pending -> running -> done | failed
    processed: int = 0
    total: int = 0
    reason: str | None = None
    report: TopicsReport | None = None


class TopicsReports:
    """Aceita pedidos de relatório e os processa em segundo plano, com o estado em memória."""

    def __init__(self, tickets: TicketSource, gateway: ModelGateway):
        self._tickets = tickets
        self._gateway = gateway
        self._jobs: dict[str, Job] = {}
        self._running: set[asyncio.Task] = set()   # sem esta referência, o asyncio pode descartar a tarefa

    def request(self, period: PeriodInput) -> str:
        if period.start > period.end:
            raise HTTPException(status_code=422, detail="A data inicial é posterior à data final")
        job_id = uuid4().hex
        self._jobs[job_id] = Job(period)
        task = asyncio.create_task(self._run(self._jobs[job_id]))
        self._running.add(task)
        task.add_done_callback(self._running.discard)
        return job_id

    def find(self, job_id: str) -> Job:
        if job_id not in self._jobs:
            raise HTTPException(status_code=404, detail="Relatório não encontrado")
        return self._jobs[job_id]

    async def _run(self, job: Job) -> None:
        job.state = "running"
        try:
            job.report = await self._build(job)
            job.state = "done"
        except* ModelUnavailable as errors:
            logger.warning("Relatório sem modelo disponível: %r", errors.exceptions)
            job.state, job.reason = "failed", "Nenhum modelo disponível para gerar o relatório"
        except* Exception:
            logger.exception("Falha ao gerar o relatório")
            job.state, job.reason = "failed", "Erro interno ao gerar o relatório"

    async def _build(self, job: Job) -> TopicsReport:
        start, end = job.period.start, job.period.end
        selected = await asyncio.to_thread(self._tickets.in_period, start, end)
        job.total = len(selected)

        # O mês inteiro não cabe numa chamada: processa em lotes, alguns por vez.
        # O primeiro lote que falha cancela os outros, para não pagar por um relatório perdido.
        slots = asyncio.Semaphore(PARALLEL_CALLS)
        async with asyncio.TaskGroup() as group:
            batches = [group.create_task(self._topics_of(selected[first:first + TICKETS_PER_CALL], job, slots))
                       for first in range(0, len(selected), TICKETS_PER_CALL)]

        totals: dict[str, dict] = {}
        for batch in batches:
            for item in batch.result():
                current = totals.setdefault(item["topic"], {"count": 0, "examples": []})
                current["count"] += item["count"]
                current["examples"] = (current["examples"] + item["examples"])[:3]

        items = [Topic(topic=name, **data) for name, data in totals.items()]
        items.sort(key=lambda t: (-t.count, t.topic))
        return TopicsReport(start=start, end=end, total_tickets=len(selected), topics=items)

    async def _topics_of(self, batch: list[dict], job: Job, slots: asyncio.Semaphore) -> list[dict]:
        content = "\n".join(f"[{t['id']}] {t['text']}" for t in batch)
        async with slots:
            answer = await self._gateway.complete(CAPABILITY, "topics", content, DEADLINE)
        job.processed += len(batch)
        return json.loads(answer)["topics"]
