# 0005. Definir retry, fallback técnico e modelo fraco por feature

- Status: aceita
- Data: 2026-12-16
- Nível: solução

## Contexto

Há dois tipos de fallback. O técnico troca de provider e devolve a mesma resposta, então só depende de prazo. O fallback com modelo fraco devolve uma resposta possivelmente pior, e aceitar isso é uma decisão de produto sobre quem consome a resposta.

Comparei os quatro modelos direto no provider com o `scripts/compare_models.py`:

| Tarefa | Entradas | `large` contra `large` | `mini` contra `large` |
|---|---|---|---|
| `classify` | 300 tickets | iguais | iguais |
| `topics` | 3 lotes de 150 | iguais | iguais |
| `suggest` | 10 tickets | iguais | todos diferentes: 1.070 caracteres em média, contra 2.423 |
| `extract` | 300 tickets | iguais | 84 diferentes (28%): número do pedido errado em 36 (12%) e produto perdido em 51 (17%) |

Os dois `mini` deram a mesma saída em `classify`, `topics` e `extract`. Os dados brutos estão em [`docs/evidence/models/`](../evidence/models/).

## Opções consideradas

1. Fallback só técnico. Sem `large`, tudo falha, inclusive onde o `mini` acerta igual.
2. Modelo fraco para todas. A F4 passaria a abrir trocas erradas sem ninguém perceber.
3. Fallback técnico para todas e modelo fraco decidido por feature.

## Decisão

Opção 3. O mecanismo fica todo no gateway. A aplicação só traduz a falha final para o cliente.

**Tentativas.** No máximo 2 por destino: a primeira e mais uma, depois de pelo menos 0,5 s, para `500` e `429`. Timeout não se repete, porque uma segunda espera no mesmo destino gastaria o prazo que o fallback precisa. Com `429` em todos os destinos, as pausas somadas passam do prazo de 12 s da aplicação, e é ela que encerra a espera com `503`. O retry do SDK fica desligado na aplicação e no gateway, para as tentativas não se multiplicarem.

**Prazos por tentativa.** 3 s em F1, F4 e F2 (na F2, por trecho). Na F3, 18 s nos `large` e 8 s no `mini`. Com todos os destinos travados, F1 e F2 gastam 3 × 3 = 9 s, e F4, 2 × 3 = 6 s, abaixo dos 15 s. A F3 gasta 18 + 18 + 8 = 44 s, abaixo dos 60 s.

### F1 Classificar ticket: aceita o `mini`

O `mini` acertou as 300 classificações. Mesmo que errasse alguma, o ticket seria reclassificado por uma pessoa, e falhar deixaria o cliente sem confirmação. Vale responder.

### F2 Sugerir resposta: aceita o `mini`

O texto sai com menos da metade do tamanho, com a mesma abertura e os mesmos passos. O atendente lê e edita antes de enviar, então uma sugestão curta ainda adianta o trabalho.

### F3 Relatório de temas: aceita o `mini`

Os temas, as contagens e os exemplos foram idênticos nos 3 lotes. É um agregado para um painel interno, sem efeito sobre um cliente específico.

### F4 Extrair dados do pedido: não aceita o `mini`

O `mini` pega o primeiro número de seis dígitos do texto, que pode ser o da nota fiscal, e nunca identifica o produto. O erro tem formato válido, então a validação da aplicação não o pega:

```
Nota fiscal 530720. O smartwatch do pedido #117367 veio quebrado
large: {"order_number": "#117367", "product": "smartwatch"}
mini:  {"order_number": "#530720", "product": null}
```

A automação não tem revisão humana, e um campo errado vira uma troca errada, que custa frete, estoque e cliente. Uma em cada oito sairia com o pedido errado. Sem `large`, a F4 responde `503`.

## Consequências

- A queda de um provider não aparece para o usuário, fora um atraso medido de 2,5 s quando ele devolve `500`, 3 s quando trava e 5 s quando devolve `429`, porque o gateway respeita o `Retry-After` de 2 s.
- O fallback com `mini` não é sinalizado na resposta. Ele aparece nos logs do gateway e em `/admin/calls`.
- Sem circuit breaker, toda requisição tenta o primário antes, mesmo durante uma queda longa, e paga esse atraso.
- Durante uma queda dupla, trocas e devoluções esperam. É uma parada visível, e preferimos isso a trocas erradas.
- O `mini` usado é só o da OpenAI. Se ela cair inteira e o `claude-fake-large` cair junto, as features falham. O caso é raro e não justifica um quarto destino, que também aumentaria o pior tempo de espera.

## Evidência

`tests/behavior/test_resilience.py` provoca cada caso e confere a sequência exata de tentativas em `/admin/calls`.
