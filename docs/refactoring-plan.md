# Plano de refatoração

O objetivo é trocar a dependência de provider, modelo e credencial por uma dependência de contrato, sem mudar o comportamento. Os juízes são a suíte de caracterização e a métrica de acoplamento.

## Ponto de partida

Medição da `v1-coupled` ([CSV](../metrics/results/v1-coupled.csv), [gráfico](../metrics/results/v1-coupled.svg)):

| Componente | Ca | Ce | I | A | D | Zona de dor |
|---|---|---|---|---|---|---|
| `config` | 6 | 0 | 0,00 | 0,00 | 1,00 | sim |
| `schemas` | 5 | 0 | 0,00 | 0,00 | 1,00 | sim |
| `llm` | 4 | 1 | 0,20 | 0,00 | 0,80 | sim |
| `tickets` | 1 | 1 | 0,50 | 0,00 | 0,50 | não |
| as quatro features | 1 | 3 ou 4 | 0,75 a 0,80 | 0,00 | 0,20 a 0,25 | não |
| `main` | 0 | 5 | 1,00 | 0,00 | 0,00 | não |

As features parecem saudáveis pela métrica, e mesmo assim são elas que param quando um provider cai. O número que explica isso é o de `llm` e `config`: quatro e seis componentes dependem de dois módulos concretos que mudam com o fornecedor.

## Plano original

| Componente | Problema | Estratégia |
|---|---|---|
| `llm` | Concreto, importado pelas quatro features | Aumentar A no que é muito importado: criar `ports` com o protocolo `ModelGateway`. O cliente vai para `gateway`, importado só pelo `main` |
| features | Chamam a função do provider e escolhem o modelo | Inverter a dependência: receber o `ModelGateway` por parâmetro |
| `config` | Guarda chaves e nomes de modelo | Tirar o conteúdo volátil: fica com URL, chave do gateway e nomes lógicos |
| `schemas` | Concreto e muito importado | Não mexer. É tipo de valor, estável por natureza ([ADR 0007](adr/0007-leitura-da-metrica.md)) |
| `tickets` | Nenhum, pela medição | Não mexer |

Herança não entrou em nenhum passo. As dependências são compostas no `main`, por parâmetro.

## Critério de pronto

1. Nenhum componente na zona de dor (A < 0,5, I < 0,5 e D ≥ 0,5), fora `schemas`.
2. O cliente do gateway em um único componente, importado só pelo `main`.
3. Suíte de caracterização passando sem nenhuma alteração.
4. Nenhum nome de modelo físico nem chave de provider em `app/`.

## Piloto: `classification`

Escolhi a F1 por ser a menor e a mais coberta pela suíte, com cinco combinações de categoria e prioridade. O piloto criou `ports` e `gateway`, passou a F1 para eles e deixou as outras três como estavam.

| Componente | Antes | Depois |
|---|---|---|
| `classification` | Ca 1, Ce 3, D 0,25 | Ca 1, Ce 3, D 0,25 |
| `llm` | Ca 4, D 0,80 | Ca 3, D 0,75 |
| `config` | Ca 6, D 1,00 | **Ca 7**, D 1,00 |
| `ports` | não existia | Ca 2, A 1,00, D 0,00 |
| `gateway` | não existia | Ca 1, Ce 2, D 0,33 |

A medição completa está em [`evidence/pilot/pilot.csv`](evidence/pilot/pilot.csv). A suíte passou inteira no código do piloto, e as 5 chamadas da F1 saíram pelo gateway enquanto as outras features ainda falavam direto com os providers.

## Revisão do plano

**`config` sai, em vez de encolher.** O piloto mostrou que o passo previsto para ele piorava o problema: o adaptador novo também passou a importá-lo, e o Ca subiu de 6 para 7. Trocar o conteúdo volátil por nomes lógicos deixaria o módulo igualmente concreto e ainda mais importado. Olhando o conteúdo, nada ali era compartilhado: cada nome de capacidade pertence a uma feature, o tamanho do lote é só do relatório, e URL e chave só interessam a quem monta o cliente. Cada valor foi para o dono, e o ambiente passou a ser lido no `main`.

**`tickets` entra no plano.** Ele só estava fora da zona de dor porque importava `config`. Sem esse import, ficaria com I 0,00 e D 1,00, e o relatório continuaria preso a um arquivo JSONL. O relatório passou a depender do protocolo `TicketSource`, em `ports`, e o `tickets` virou o adaptador que lê o arquivo.

**Banco e chaves virtuais ficam para depois da tag.** Na `v2-decoupled`, a aplicação usa a chave mestra do gateway. É uma chave do próprio gateway, o mínimo que a tag exige, e permite validar a refatoração sem subir o Postgres. A chave com orçamento e limite entra na `main`.

## Handoff para o agente

Usei o Claude Code, com o modelo Claude Opus 5.5. Ele recebeu o enunciado, o código da v1, o README do provider simulado, o CSV da v1 e a suíte já gravada. Ficou combinado que:

- `provider-fake/`, `edge/`, `data/` e os snapshots da suíte não mudam;
- a régua da métrica é a do enunciado, e o script foi conferido à mão contra três módulos (`config`, `llm` e `tickets`) antes de servir de juiz;
- cada etapa só é aceita depois de medir e de rodar a suíte contra o compose.

O que foi aceito e o que voltou:

| Etapa | Juiz | Resultado |
|---|---|---|
| Piloto (`classification`) | Suíte | Aceito: 20 de 20 |
| Piloto (`classification`) | Métrica | `config` piorou, com Ca de 6 para 7. O passo previsto para ele foi rejeitado, e o plano mudou |
| Refatoração completa | Métrica | Aceita: só `schemas` na zona de dor |
| `compose.yaml` da `v2` | `docker compose config` | Rejeitado: chave duplicada, com o serviço `gateway` inserido no lugar errado. Reescrito |
| Refatoração completa | Suíte original, sem alteração | Aceita: 20 de 20, com todas as chamadas chegando ao provider pelo gateway |
| Chaves virtuais (`main`) | Healthcheck do gateway | Rejeitado: uma chave de demonstração tinha 14 caracteres, e o LiteLLM exige 16 |
| Versão final (`main`) | `characterization` e `behavior` | Aceita. A medição corrigiu o ADR de fallback, que estimava 1 s de atraso quando o primário devolve `500`. São 2,5 s |

A métrica e a suíte pegam coisas diferentes. O problema do `config` passaria em todos os testes, e a chave curta não aparece em nenhuma métrica.

## Resultado

Medição da `v2-decoupled` ([CSV](../metrics/results/v2-decoupled.csv), [gráfico](../metrics/results/v2-decoupled.svg)):

| Componente | Ca | Ce | I | A | D | Zona de dor |
|---|---|---|---|---|---|---|
| `ports` | 6 | 0 | 0,00 | 1,00 | 0,00 | não |
| `schemas` | 5 | 0 | 0,00 | 0,00 | 1,00 | exceção declarada |
| `gateway` | 1 | 1 | 0,50 | 0,00 | 0,50 | não |
| `tickets` | 1 | 1 | 0,50 | 0,00 | 0,50 | não |
| as quatro features | 1 | 2 | 0,67 | 0,00 | 0,33 | não |
| `main` | 0 | 7 | 1,00 | 0,00 | 0,00 | não |

Os quatro critérios de pronto foram atendidos. A suíte passou inteira, sem alteração, e as 13 chamadas que ela gerou chegaram ao provider pelo gateway.
