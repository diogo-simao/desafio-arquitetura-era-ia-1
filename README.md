# Helpdesk com IA atrás de um AI Gateway

Evolução do repositório [desafio-arquitetura-era-ia-1](https://github.com/devfullcycle/desafio-arquitetura-era-ia-1), da aplicação acoplada (tag `v1-coupled`) até a versão em que modelo, provider e limite de gasto são configuração (`main`).

## Visão geral

As quatro features do helpdesk pedem uma capacidade lógica a um AI Gateway (LiteLLM Proxy), que decide o modelo físico, guarda as chaves dos providers, controla orçamento e limite e trata timeout, retry e fallback. A aplicação só conhece o endereço do gateway, uma chave própria e quatro nomes. Classificação e extração respondem de forma síncrona, a sugestão de resposta chega em streaming, e o relatório de temas roda em segundo plano.

Quando um provider cai, as quatro features continuam respondendo: o gateway tenta no máximo duas vezes o primário e passa para o modelo equivalente do outro provider. Se nenhum modelo `large` responde, três features aceitam um modelo fraco. A extração de dados do pedido falha com `503`, porque o modelo fraco erra o número do pedido e a automação de trocas não tem revisão humana. Se os dois providers caem inteiros, tudo falha de forma explícita e dentro do prazo, sem `504` da borda.

```
navegador ──> edge (nginx) ──> app (FastAPI) ──> gateway (LiteLLM) ──┬──> provider openai
                                                    │                └──> provider anthropic
                                                    └── gateway-db (chaves e gasto)
```

## Diagnóstico da v1

Medido na aplicação recebida, pela borda, com `./scripts/diagnose_v1.sh docs/evidence/v1`. O script entrou no commit seguinte à tag `v1-coupled`, com `app/` ainda idêntico ao original. As respostas e os registros completos de `/admin/calls` estão em [`docs/evidence/v1/`](docs/evidence/v1/).

Nos comandos abaixo, `$TICKET` é:

```bash
TICKET='{"ticket_id": "TK-00042", "text": "Meu pedido #481516 não chegou e já passou do prazo, urgente"}'
```

### 1. O relatório do mês não chega, e a conta continua

```bash
curl -s -o /dev/null -w '%{http_code} %{time_total}s\n' -X POST localhost:8000/reports/topics \
  -H 'Content-Type: application/json' -d '{"start": "2026-08-01", "end": "2026-08-31"}'
curl -s 'localhost:8090/admin/calls?last=5000' | python3 -c 'import json,sys; print(len(json.load(sys.stdin)))'
```

**Observado:** `504` da borda em 30,0 s. Naquele momento o provider tinha recebido 4 chamadas. A aplicação continuou sozinha até completar as 34, cerca de 5 minutos depois do `504`: 222 mil tokens de entrada e 12 mil de saída, US$ 0,85 por um relatório que ninguém recebeu. Cada nova tentativa do usuário paga tudo de novo.

**Causa:** o laço de [`report.py`](https://github.com/devfullcycle/desafio-arquitetura-era-ia-1/blob/main/app/helpdesk/report.py) chama o modelo para cada lote de 150 tickets, um depois do outro, dentro da requisição HTTP. São 34 lotes de cerca de 10 s, e o `proxy_read_timeout` da borda é de 30 s. A rota é síncrona, e nada avisa o laço de que o cliente foi embora.

### 2. O atendente espera sem ver nada

```bash
curl -s -o /dev/null -w 'primeiro byte %{time_starttransfer}s, total %{time_total}s\n' \
  -X POST localhost:8000/tickets/reply-suggestion -H 'Content-Type: application/json' -d "$TICKET"
```

**Observado:** em três execuções, o primeiro byte chegou em 15,96 s, junto com o último. O modelo começou a gerar aos 0,8 s, e esse texto ficou retido por 15 s.

**Causa:** `call_anthropic`, em `llm.py`, pede a resposta inteira, sem `stream`, e `suggestion.py` só devolve o objeto completo.

### 3. Um provider fora do ar para metade do helpdesk

```bash
curl -s -X POST localhost:8090/admin/failures -H 'Content-Type: application/json' \
  -d '{"provider": "anthropic", "mode": "error_500"}'
```

**Observado:**

| Falha | F1 | F2 | F3 (um dia) | F4 |
|---|---|---|---|---|
| `anthropic` em `error_500` | 200 | **500** em 1,5 s | **500** em 1,5 s | 200 |
| `openai` em `error_500` | **500** em 1,4 s | 200 | 200 | **500** em 1,3 s |
| `openai` em `timeout` | **504** em 30,0 s | | | |

Cada requisição que falhou com `500` gerou 3 chamadas em `/admin/calls`, todas no mesmo modelo quebrado. Com o provider travado, a classificação, que o cliente espera na tela, só termina quando a borda desiste.

**Causa:** em `config.py`, cada feature tem um único modelo de um único provider. Em `llm.py`, os clientes são criados sem `timeout` nem `max_retries`, então valem os padrões dos SDKs ([registro](docs/evidence/v1/dor3-sdk-defaults.txt)): leitura de 600 s e 2 retries. São 20 vezes a paciência da borda, e os retries só insistem no mesmo destino.

### 4. Trocar o modelo exige mudar código e reconstruir

```bash
sed -i 's/^CLASSIFICATION_MODEL = .*/CLASSIFICATION_MODEL = "gpt-fake-mini"/' app/helpdesk/config.py
docker compose restart app          # não basta: o código está dentro da imagem
docker compose up -d --build --force-recreate --wait app
git checkout -- app/helpdesk/config.py
```

**Observado:** com o código alterado e só o `restart`, a F1 continuou no `gpt-fake-large`. Ela passou para o `gpt-fake-mini` depois de reconstruir a imagem e recriar o container, o que levou 4 s nesta máquina, com as dependências em cache. Em produção, esse é um ciclo completo de build e deploy ([registro](docs/evidence/v1/dor4.txt)).

**Causa:** `CLASSIFICATION_MODEL` e as outras três constantes ficam em `config.py`, que o `Dockerfile` copia para a imagem. O nome do modelo também está preso ao provider: trocar a classificação para a Anthropic exigiria mudar `classification.py`, que chama `call_openai`.

## Como rodar

Requisitos: Docker com Compose v2 e Python 3.12 no host, só para o script de métrica.

```bash
cp .env.example .env
docker compose up -d --build --wait
curl -s localhost:8000/health
```

A primeira subida baixa a imagem do LiteLLM. Com as imagens em disco, o ambiente sobe em cerca de 35 s. Se as portas 8000, 8090 ou 4000 estiverem em uso, mude `EDGE_PORT`, `PROVIDER_PORT` ou `GATEWAY_PORT` no `.env`.

Testes, com o ambiente no ar. Eles rodam num container na rede do compose, sem instalar nada no host:

```bash
./tests/run.sh characterization   # o resultado das 4 features é o mesmo da v1
./tests/run.sh behavior           # tempos, contratos, falhas e governança (cerca de 7 min)
```

A suíte de caracterização nas tags é a original, com as quatro features síncronas. Na `main`, ela remonta o streaming e espera o relatório antes de comparar com os mesmos snapshots. Para rodar numa tag:

```bash
git worktree add ../v2 v2-decoupled && cd ../v2
cp .env.example .env && docker compose up -d --build --wait
./tests/run.sh characterization
```

Métrica de acoplamento, que grava o CSV e o gráfico em `metrics/results/`:

```bash
python3 metrics/measure.py app/helpdesk --name main
git worktree add ../v1 v1-coupled
python3 metrics/measure.py ../v1/app/helpdesk --name v1-coupled
```

| Pasta | Conteúdo |
|---|---|
| `app/helpdesk/` | A aplicação. `gateway.py` é o único componente que chama o gateway, e só o `main.py` o importa |
| `gateway/` | Modelos, capacidades, resiliência (`config.yaml`) e chaves com limites (`keys.yaml`) |
| `tests/` | `characterization/` e `behavior/` |
| `metrics/` | Script e resultados das três versões |
| `docs/` | ADRs, plano de refatoração e medições brutas (`evidence/`) |
| `scripts/` | Diagnóstico da v1 e comparação dos modelos |

Serviços do compose: `edge`, `app`, `gateway`, `provider-fake` e `gateway-db`, o Postgres que guarda as chaves do gateway ([ADR 0008](docs/adr/0008-postgres-do-gateway.md)).

## Métrica

| v1-coupled | v2-decoupled | main |
|---|---|---|
| ![v1-coupled](metrics/results/v1-coupled.svg) | ![v2-decoupled](metrics/results/v2-decoupled.svg) | ![main](metrics/results/main.svg) |

**`v1-coupled`.** Três componentes na zona de dor. `config` (D 1,00) tem seis dependentes e guarda o que mais muda: chaves, endereços e nomes de modelo. `llm` (D 0,80) tem quatro e mistura dois SDKs. `schemas` (D 1,00) só tem tipos.

**`v2-decoupled`.** `llm` e `config` deixaram de existir. No lugar, as features importam `ports` (A 1,00, D 0,00), que só tem contratos, e o cliente concreto ficou em `gateway`, com um único importador. As features foram de D 0,20 ou 0,25 para 0,33. O número piorou um pouco porque elas têm menos dependências de saída (2 em vez de 3 ou 4), o que reduz a instabilidade calculada. Elas ficaram mais simples, e nenhuma depende mais de provider.

**`main`.** A estrutura é a mesma. `ports` foi para A 0,67 e D 0,33 porque ganhou a exceção `ModelUnavailable`, que é uma classe concreta. Ela faz parte do contrato: é por ela que as features e o `main` sabem que nenhum modelo respondeu, sem conhecer os erros do SDK.

**Exceção declarada:** só `schemas`, por ser tipo de valor, estável por natureza ([ADR 0007](docs/adr/0007-leitura-da-metrica.md)). `gateway` e `tickets` estão no limite, com I 0,50 e D 0,50, e fora da zona. São adaptadores com um único importador.

## Tabela de capacidades

| Capacidade lógica | Feature | Modelo primário | Fallback técnico | Modelo fraco | Tentativas por destino |
|---|---|---|---|---|---|
| `ticket-classification` | F1 | `gpt-fake-large` | `claude-fake-large` | aceita `gpt-fake-mini` | 2 no primário, 2 no fallback, 2 no fraco |
| `reply-suggestion` | F2 | `claude-fake-large` | `gpt-fake-large` | aceita `gpt-fake-mini` | 2 no primário, 2 no fallback, 2 no fraco |
| `topics-report` | F3 | `claude-fake-large` | `gpt-fake-large` | aceita `gpt-fake-mini` | 2 no primário, 2 no fallback, 2 no fraco, por lote |
| `order-extraction` | F4 | `gpt-fake-large` | `claude-fake-large` | não aceita | 2 no primário, 2 no fallback |

O número é o máximo. São 2 tentativas para `500` e `429`, com pausa de pelo menos 0,5 s entre elas, e 1 para timeout. Cada tentativa tem prazo de 3 s em F1, F2 e F4. Na F3, são 18 s nos `large` e 8 s no `mini`.

## Tabela de fallback

O que acontece quando nenhum modelo `large` está disponível (`gpt-fake-large` e `claude-fake-large` em `error_500`):

| Feature | Comportamento | Status | Resposta |
|---|---|---|---|
| F1 | Responde com o `mini` | `200` | A mesma do `large` |
| F2 | Responde com o `mini` | `200`, streaming | Sugestão mais curta, cerca de 1.000 caracteres em vez de 2.400 |
| F3 | Gera o relatório com o `mini` | `202`, depois `303` e `200` | A mesma do `large` |
| F4 | Falha | `503` | `{"detail": "Nenhum modelo disponível no momento"}` |

Se os dois providers caírem inteiros, F1, F2 e F4 respondem o mesmo `503`, e a tarefa da F3 chega a `{"state": "failed", "reason": "Nenhum modelo disponível para gerar o relatório"}`. A mesma resposta vale quando o gateway recusa a aplicação por orçamento ou limite, ou está fora do ar.

Para reproduzir:

```bash
for m in '"openai", "model": "gpt-fake-large"' '"anthropic", "model": "claude-fake-large"'; do
  curl -s -X POST localhost:8090/admin/failures -H 'Content-Type: application/json' \
    -d "{\"provider\": $m, \"mode\": \"error_500\"}" > /dev/null
done
curl -si -X POST localhost:8000/tickets/extraction -H 'Content-Type: application/json' -d "$TICKET"
curl -s 'localhost:8090/admin/calls?last=10'
curl -s -X POST localhost:8090/admin/reset
```

## Fluxos

Tempos medidos pela borda, com o provider no modo normal ([saída completa](docs/evidence/main/behavior.txt)):

| Feature | Modo | Medido | Limite |
|---|---|---|---|
| F1 | Síncrono | 1,1 s nas cinco execuções | 3 s |
| F2 | Streaming (SSE) | primeiro trecho em 0,83 s, texto completo em 16,2 s | primeiro trecho em 1,5 s |
| F3 | Assíncrono | aceite em 0,01 s, relatório dos 5.000 tickets em 87 s, com 34 chamadas | aceite em 1 s |
| F4 | Síncrono | 1,1 s | 15 s |

### F1 Classificar ticket: síncrono

```bash
curl -s -X POST localhost:8000/tickets/classification -H 'Content-Type: application/json' \
  -d '{"ticket_id": "TK-00042", "text": "Meu pedido #481516 não chegou e já passou do prazo, urgente"}'
```

```
{"ticket_id":"TK-00042","category":"delivery","priority":"high"}
```

### F2 Sugerir resposta: streaming

```bash
curl -N -X POST localhost:8000/tickets/reply-suggestion -H 'Content-Type: application/json' \
  -d '{"ticket_id": "TK-00042", "text": "Meu pedido #481516 não chegou e já passou do prazo, urgente"}'
```

Cada evento traz um trecho em `chunk`, e o texto é a concatenação deles. O evento `end` marca o fim. Se a geração falhar no meio, o último evento é `error`, e o texto recebido até ali está incompleto. Se nenhum modelo responder antes do primeiro trecho, a resposta é um `503` comum, em JSON.

```
data: {"chunk": "Olá!"}

data: {"chunk": " Sin"}
...
event: end
data: {"ticket_id": "TK-00042"}
```

### F3 Relatório de temas: assíncrono

```bash
curl -si -X POST localhost:8000/reports/topics -H 'Content-Type: application/json' \
  -d '{"start": "2026-08-01", "end": "2026-08-31"}'      # 202, com Location e Retry-After
curl -si localhost:8000/reports/topics/status/<id>       # 200 até terminar, 303 quando pronto
curl -s localhost:8000/reports/topics/<id>               # o relatório
```

O status responde `{"state": "running", "progress": "1800/5000"}` durante o processamento, `{"state": "failed", "reason": "..."}` em caso de falha e `303` com o `Location` do relatório no fim. O corpo do `202` é `{"state": "pending"}`, um campo a mais em relação ao contrato sugerido. Um `id` desconhecido, ou um relatório ainda não pronto, responde `404`. Para esperar e já seguir para o resultado:

```bash
location=$(curl -si -X POST localhost:8000/reports/topics -H 'Content-Type: application/json' \
  -d '{"start": "2026-08-01", "end": "2026-08-31"}' | tr -d '\r' | awk 'tolower($1) == "location:" {print $2}')
while [ "$(curl -s -o /dev/null -w '%{http_code}' "localhost:8000$location")" = 200 ]; do
  state=$(curl -s "localhost:8000$location"); echo "$state"
  case "$state" in *failed*) break ;; esac; sleep 5
done
curl -sL "localhost:8000$location"
```

### F4 Extrair dados do pedido: síncrono

```bash
curl -s -X POST localhost:8000/tickets/extraction -H 'Content-Type: application/json' \
  -d '{"ticket_id": "TK-00042", "text": "Nota fiscal 530720. O smartwatch do pedido #117367 veio quebrado"}'
```

```
{"ticket_id":"TK-00042","order_number":"#117367","product":"smartwatch"}
```

## Troca de modelo

1. Abra `gateway/config.yaml`.
2. Na capacidade desejada, troque a âncora do primário. Para a F1 usar o `mini`, por exemplo, mude `*gpt-large` para `*gpt-mini`:

   ```yaml
   - model_name: ticket-classification
     litellm_params: {<<: *gpt-mini, timeout: 3, stream_timeout: 3}
   ```

   As âncoras disponíveis são `*gpt-large`, `*gpt-mini`, `*claude-large` e `*claude-mini`. Cada uma leva junto o provider, a credencial e o preço.
3. Reinicie só o gateway, esperando ele ficar pronto:

   ```bash
   docker compose up -d --wait --no-deps --force-recreate gateway
   ```

Para conferir, chame a F1 e veja o modelo na última chamada. O horário de início do `app` não muda:

```bash
docker inspect -f '{{.State.StartedAt}}' "$(docker compose ps -q app)"
curl -s -X POST localhost:8000/tickets/classification -H 'Content-Type: application/json' -d "$TICKET"
curl -s 'localhost:8090/admin/calls?last=1'
```

Na medição, o gateway voltou em 19 s, a chamada seguinte saiu no `gpt-fake-mini`, e o `app` manteve o mesmo horário de início ([registro](docs/evidence/main/model-swap.txt)). Enquanto o gateway reinicia, as features respondem `503`.

## Roteiro de governança

As chaves e os limites estão em `gateway/keys.yaml`, e os valores delas, no `.env.example`. As duas chaves de demonstração chamam o gateway direto:

```bash
curl -s -X POST localhost:8090/admin/reset

ask() {
  curl -s -w '\nstatus %{http_code}, ' -X POST localhost:4000/v1/chat/completions \
    -H "Authorization: Bearer $1" -H 'Content-Type: application/json' \
    -d '{"model": "ticket-classification", "messages": [{"role": "user", "content": "TASK: classify\nMeu pedido não chegou"}]}'
  curl -s 'localhost:8090/admin/calls?last=5000' \
    | python3 -c 'import json,sys; print(len(json.load(sys.stdin)), "chamadas no provider")'
}
```

**Orçamento** (US$ 0,0001 por 30 dias). A primeira chamada passa e já estoura o valor. As seguintes são recusadas:

```bash
ask sk-demo-orcamento
ask sk-demo-orcamento
```

```
status 200, 1 chamadas no provider
{"error":{"message":"Budget has been exceeded! Key=demo-orcamento ... Max budget: 0.0001","type":"budget_exceeded","param":null,"code":"429"}}
status 429, 1 chamadas no provider
```

O gasto fica guardado no banco. Numa segunda execução, a primeira chamada já é recusada. Para repetir do zero, use `docker compose down -v` e suba de novo.

**Limite de requisições** (2 por minuto). A terceira chamada dentro do mesmo minuto é recusada:

```bash
ask sk-demo-limite-rpm
ask sk-demo-limite-rpm
ask sk-demo-limite-rpm
```

```
status 200, 2 chamadas no provider
status 200, 3 chamadas no provider
{"error":{"message":"Rate limit exceeded for api_key: ... Current limit: 2, Remaining: 0. ...","type":"throttling_error","param":null,"code":"429"}}
status 429, 3 chamadas no provider
```

Se o minuto virar entre as chamadas, a contagem recomeça. Nesse caso, repita as três.

## Mapa de decisões

| ADR | Nível | Resumo |
|---|---|---|
| [0001](docs/adr/0001-dois-providers-equivalentes.md) | corporativa | Nenhuma IA vai para produção sem um destino equivalente em outro provider |
| [0002](docs/adr/0002-gateway-litellm-self-hosted.md) | solução | LiteLLM Proxy, self-hosted, entre a aplicação e os providers |
| [0003](docs/adr/0003-capacidades-logicas.md) | solução | Uma capacidade lógica por feature, com os primários da v1 |
| [0004](docs/adr/0004-modo-de-execucao.md) | solução | F1 e F4 síncronas, F2 em streaming, F3 assíncrona com estado em memória |
| [0005](docs/adr/0005-politica-de-fallback.md) | solução | Fallback técnico para todas, modelo fraco para F1, F2 e F3, falha explícita na F4 |
| [0006](docs/adr/0006-governanca-de-chaves.md) | solução | Uma chave por aplicação, com teto de US$ 100 por mês e 600 requisições por minuto |
| [0007](docs/adr/0007-leitura-da-metrica.md) | software | Critério de pronto pela zona de dor, com `schemas` como única exceção |
| [0008](docs/adr/0008-postgres-do-gateway.md) | solução | Postgres dedicado ao gateway, para chaves e gasto acumulado |

O plano, o piloto e o registro do trabalho com o agente estão em [`docs/refactoring-plan.md`](docs/refactoring-plan.md).
