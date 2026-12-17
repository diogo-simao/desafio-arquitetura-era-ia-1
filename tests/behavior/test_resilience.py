"""Timeout, retry e fallback de cada feature (docs/adr/0005 e a tabela de fallback do README)."""

import pytest

GPT, CLAUDE, MINI = "gpt-fake-large", "claude-fake-large", "gpt-fake-mini"
CLASSIFICATION, EXTRACTION = "/tickets/classification", "/tickets/extraction"
DAY = {"start": "2026-08-01", "end": "2026-08-01"}
UNAVAILABLE = {"detail": "Nenhum modelo disponível no momento"}


@pytest.mark.parametrize("path", [CLASSIFICATION, EXTRACTION])
@pytest.mark.parametrize("mode, status", [("error_500", 500), ("error_429", 429)])
def test_sync_features_fall_back_to_the_other_provider(provider, helpdesk, note, path, mode, status):
    provider.fail("openai", mode)
    response, seconds = helpdesk.post(path)
    note(seconds=round(seconds, 2), attempts=provider.attempts())
    assert response.status_code == 200
    assert provider.attempts() == [(GPT, status), (GPT, status), (CLAUDE, 200)]


def test_suggestion_falls_back_to_the_other_provider(provider, helpdesk, note):
    provider.fail("anthropic", "error_500")
    stream = helpdesk.suggest()
    note(first_chunk=round(stream.first_chunk, 2), attempts=provider.attempts())
    assert stream.events[-1][0] == "end"
    assert provider.attempts() == [(CLAUDE, 500), (CLAUDE, 500), (GPT, 200)]


def test_report_falls_back_to_the_other_provider(provider, helpdesk, note):
    provider.fail("anthropic", "error_500")
    accepted, _ = helpdesk.post("/reports/topics", DAY)
    done, seconds = helpdesk.wait_report(accepted.headers["location"], 60)
    note(seconds=round(seconds, 1), attempts=provider.attempts())
    assert done.status_code == 303
    assert provider.attempts() == [(CLAUDE, 500), (CLAUDE, 500), (GPT, 200)]


# Sem nenhum modelo large

def test_classification_accepts_the_weak_model(provider, helpdesk, note):
    provider.fail_large()
    response, seconds = helpdesk.post(CLASSIFICATION)
    note(seconds=round(seconds, 2), body=response.json(), attempts=provider.attempts())
    assert response.json() == {"ticket_id": "TK-00042", "category": "delivery", "priority": "high"}
    assert provider.attempts() == [(GPT, 500)] * 2 + [(CLAUDE, 500)] * 2 + [(MINI, 200)]


def test_suggestion_accepts_the_weak_model(provider, helpdesk, note):
    provider.fail_large()
    stream = helpdesk.suggest()
    note(first_chunk=round(stream.first_chunk, 2), chars=len(stream.text), attempts=provider.attempts())
    assert stream.events[-1][0] == "end"
    assert provider.attempts() == [(CLAUDE, 500)] * 2 + [(GPT, 500)] * 2 + [(MINI, 200)]


def test_report_accepts_the_weak_model(provider, helpdesk, note):
    provider.fail_large()
    accepted, _ = helpdesk.post("/reports/topics", DAY)
    done, seconds = helpdesk.wait_report(accepted.headers["location"], 60)
    note(seconds=round(seconds, 1), attempts=provider.attempts())
    assert done.status_code == 303
    assert provider.attempts() == [(CLAUDE, 500)] * 2 + [(GPT, 500)] * 2 + [(MINI, 200)]


def test_extraction_refuses_the_weak_model(provider, helpdesk, note):
    provider.fail_large()
    response, seconds = helpdesk.post(EXTRACTION)
    note(seconds=round(seconds, 2), body=response.json(), attempts=provider.attempts())
    assert (response.status_code, response.json()) == (503, UNAVAILABLE)
    assert provider.attempts() == [(GPT, 500)] * 2 + [(CLAUDE, 500)] * 2


# Providers inteiros fora do ar ou travados

@pytest.mark.parametrize("mode", ["error_500", "error_429", "timeout"])
def test_screen_features_fail_explicitly_without_any_provider(provider, helpdesk, note, mode):
    provider.fail("openai", mode)
    provider.fail("anthropic", mode)
    times = {}
    for path in (CLASSIFICATION, EXTRACTION):
        response, times[path] = helpdesk.post(path)
        assert (response.status_code, response.json()) == (503, UNAVAILABLE)
    stream = helpdesk.suggest()
    times["/tickets/reply-suggestion"] = stream.total
    note(seconds={k: round(v, 1) for k, v in times.items()}, attempts=provider.attempts())
    assert (stream.status, stream.body) == (503, UNAVAILABLE)
    assert max(times.values()) < 15


@pytest.mark.parametrize("mode", ["error_500", "error_429", "timeout"])
def test_report_fails_visibly_without_any_provider(provider, helpdesk, note, mode):
    provider.fail("openai", mode)
    provider.fail("anthropic", mode)
    accepted, _ = helpdesk.post("/reports/topics", {"start": "2026-08-01", "end": "2026-08-31"})
    failed, seconds = helpdesk.wait_report(accepted.headers["location"], 60)
    note(seconds=round(seconds, 1), body=failed.json(), calls=len(provider.calls()))
    assert failed.json() == {"state": "failed", "reason": "Nenhum modelo disponível para gerar o relatório"}


@pytest.mark.parametrize("path", [CLASSIFICATION, EXTRACTION])
@pytest.mark.parametrize("mode", ["timeout", "slow"])
def test_stuck_primary_does_not_hang_sync_features(provider, helpdesk, note, path, mode):
    provider.fail("openai", mode)
    response, seconds = helpdesk.post(path)
    note(seconds=round(seconds, 2), attempts=[c["model"] for c in provider.calls()])
    assert response.status_code == 200
    assert seconds < 15
    assert [c["model"] for c in provider.calls()] == [GPT, CLAUDE]   # timeout não se repete


@pytest.mark.parametrize("mode", ["timeout", "slow"])
def test_stuck_primary_does_not_hang_the_suggestion(provider, helpdesk, note, mode):
    provider.fail("anthropic", mode)
    stream = helpdesk.suggest()
    note(first_chunk=round(stream.first_chunk, 2), attempts=[c["model"] for c in provider.calls()])
    assert stream.events[-1][0] == "end"
    assert stream.first_chunk < 15


@pytest.mark.parametrize("provider_name", ["anthropic", "openai"])
def test_midstream_failure_reaches_the_client_as_an_error_event(provider, helpdesk, note, provider_name):
    if provider_name == "openai":   # a falha no meio acontece no destino de fallback
        provider.fail("anthropic", "error_500")
    provider.fail(provider_name, "midstream_error")
    stream = helpdesk.suggest()
    note(chunks=len(stream.events) - 1, last=stream.events[-1], attempts=provider.attempts())
    assert stream.status == 200
    assert stream.text
    assert stream.events[-1] == ("error", {"ticket_id": "TK-00042", "message": "A geração foi interrompida"})
