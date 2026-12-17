"""O modo de execução de cada feature, com o provider no modo normal (docs/adr/0004)."""

DAY = {"start": "2026-08-01", "end": "2026-08-01"}
MONTH = {"start": "2026-08-01", "end": "2026-08-31"}


def test_classification_answers_within_3_seconds(provider, helpdesk, note):
    times = []
    for _ in range(5):
        response, seconds = helpdesk.post("/tickets/classification")
        assert response.status_code == 200
        times.append(round(seconds, 2))
    note(seconds=times)
    assert max(times) < 3


def test_extraction_answers_at_once(provider, helpdesk, note):
    response, seconds = helpdesk.post("/tickets/extraction")
    note(seconds=round(seconds, 2))
    assert response.status_code == 200
    assert seconds < 3


def test_suggestion_streams_from_the_start(provider, helpdesk, note):
    stream = helpdesk.suggest()
    note(first_chunk=round(stream.first_chunk, 2), total=round(stream.total, 2), chunks=len(stream.events) - 1)
    assert stream.headers["content-type"].startswith("text/event-stream")
    assert stream.first_chunk < 1.5
    assert stream.first_chunk < stream.total / 2
    assert stream.events[-1] == ("end", {"ticket_id": "TK-00042"})


def test_report_follows_request_reply(provider, helpdesk):
    accepted, _ = helpdesk.post("/reports/topics", DAY)
    assert accepted.status_code == 202
    assert accepted.headers["retry-after"] == "5"
    location = accepted.headers["location"]

    running = helpdesk.get(location)
    assert running.status_code == 200
    assert running.json()["state"] in ("pending", "running")
    result = location.replace("/status", "")
    assert helpdesk.get(result).status_code == 404   # ainda não existe

    done, _ = helpdesk.wait_report(location, 30)
    assert (done.status_code, done.headers["location"]) == (303, result)
    assert helpdesk.get(result).json()["total_tickets"] == 137


def test_unknown_report_is_404(helpdesk):
    assert helpdesk.get("/reports/topics/status/nao-existe").status_code == 404
    assert helpdesk.get("/reports/topics/nao-existe").status_code == 404


def test_month_report_covers_all_tickets(provider, helpdesk, note):
    accepted, seconds = helpdesk.post("/reports/topics", MONTH)
    assert (accepted.status_code, seconds < 1) == (202, True)

    # O relatório em andamento não atrapalha quem está na tela.
    response, beside = helpdesk.post("/tickets/classification")
    assert (response.status_code, beside < 3) == (200, True)

    done, total = helpdesk.wait_report(accepted.headers["location"], 400)
    assert done.status_code == 303
    report = helpdesk.get(done.headers["location"]).json()
    calls = [c for c in provider.calls() if c["task"] == "topics"]
    note(accepted_in=round(seconds, 3), classification_meanwhile=round(beside, 2), ready_in=round(total, 1),
         calls=len(calls), report=report)
    assert report["total_tickets"] == sum(t["count"] for t in report["topics"]) == 5000
    assert [c["status"] for c in calls] == [200] * 34
