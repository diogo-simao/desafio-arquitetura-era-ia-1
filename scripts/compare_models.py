#!/usr/bin/env python3
"""Compara as saídas dos quatro modelos em cada tarefa, direto no provider simulado.

    python3 scripts/compare_models.py --provider http://localhost:8090 --out docs/evidence/models

É a evidência da política de fallback: mostra onde o mini é equivalente e onde ele erra.
Usa só a biblioteca padrão e as chaves públicas do .env.example.
"""

import argparse
import json
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).parent.parent
MODELS = ["gpt-fake-large", "claude-fake-large", "gpt-fake-mini", "claude-fake-mini"]
REFERENCE = MODELS[0]
SAMPLE = 300
BATCH = 150


def keys() -> dict[str, str]:
    lines = (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
    return dict(line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))


def ask(base: str, secrets: dict, model: str, task: str, content: str) -> tuple[str, float]:
    body = {"model": model, "max_tokens": 2000, "messages": [{"role": "user", "content": f"TASK: {task}\n{content}"}]}
    headers = {"Content-Type": "application/json"}
    if model.startswith("gpt"):
        url = f"{base}/openai/v1/chat/completions"
        headers["Authorization"] = f"Bearer {secrets['FAKE_OPENAI_KEY']}"
    else:
        url = f"{base}/anthropic/v1/messages"
        headers["x-api-key"] = secrets["FAKE_ANTHROPIC_KEY"]
    start = time.monotonic()
    with urllib.request.urlopen(urllib.request.Request(url, json.dumps(body).encode(), headers), timeout=60) as r:
        answer = json.load(r)
    text = answer["choices"][0]["message"]["content"] if "choices" in answer else answer["content"][0]["text"]
    return text, time.monotonic() - start


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--provider", default="http://localhost:8090")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    secrets = keys()

    with open(ROOT / "data" / "tickets.jsonl", encoding="utf-8") as file:
        tickets = [json.loads(line) for line in file]
    sample = tickets[:: len(tickets) // SAMPLE][:SAMPLE]
    batches = [tickets[i:i + BATCH] for i in (0, 2400, 4800)]
    inputs = {
        "classify": [(t["id"], t["text"]) for t in sample],
        "extract": [(t["id"], t["text"]) for t in sample],
        "suggest": [(t["id"], t["text"]) for t in sample[:10]],
        "topics": [(b[0]["id"], "\n".join(f"[{t['id']}] {t['text']}" for t in b)) for b in batches],
    }

    args.out.mkdir(parents=True, exist_ok=True)
    summary = []
    with ThreadPoolExecutor(20) as pool:
        for task, items in inputs.items():
            outputs = {m: list(pool.map(lambda item: ask(args.provider, secrets, m, task, item[1]), items))
                       for m in MODELS}
            for model in MODELS:
                texts = [text for text, _ in outputs[model]]
                reference = [text for text, _ in outputs[REFERENCE]]
                row = {
                    "task": task, "model": model, "inputs": len(items),
                    "different_from_large": sum(a != b for a, b in zip(texts, reference)),
                    "mean_chars": round(sum(map(len, texts)) / len(texts)),
                    "mean_seconds": round(sum(s for _, s in outputs[model]) / len(texts), 2),
                }
                if task == "extract":
                    pairs = [(json.loads(a), json.loads(b)) for a, b in zip(texts, reference)]
                    row["wrong_order_number"] = sum(a["order_number"] != b["order_number"] for a, b in pairs)
                    row["wrong_product"] = sum(a["product"] != b["product"] for a, b in pairs)
                summary.append(row)
                print(json.dumps(row, ensure_ascii=False), flush=True)
            with open(args.out / f"{task}.jsonl", "w", encoding="utf-8") as file:
                for n, (ticket_id, text) in enumerate(items):
                    file.write(json.dumps({"id": ticket_id, **({} if task == "topics" else {"text": text}),
                                           **{m: outputs[m][n][0] for m in MODELS}}, ensure_ascii=False) + "\n")
    (args.out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
