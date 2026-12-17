# 0003. Nomear uma capacidade por feature

- Status: aceita
- Data: 2026-12-16
- Nível: solução

## Contexto

A aplicação precisa pedir um modelo sem saber qual é. O nome que ela usa define o que dá para mudar separadamente: se duas features usam o mesmo nome, trocar o modelo de uma troca o da outra.

As quatro têm necessidades diferentes. F1 e F4 têm saída curta e prazo de poucos segundos. A F2 é streaming. Um lote da F3 leva cerca de 10 s. E a F4 não pode usar modelo fraco.

## Opções consideradas

1. Por tamanho (`large`, `mini`). É o modelo físico com outro nome, e a aplicação continuaria decidindo o tamanho.
2. Por perfil (`rapida`, `longa`). Menos configuração, mas F1 e F4 cairiam no mesmo perfil e têm políticas de fallback opostas.
3. Uma capacidade por feature.

## Decisão

Opção 3.

| Capacidade | Primário | Fallback equivalente | Modelo fraco |
|---|---|---|---|
| `ticket-classification` | `gpt-fake-large` | `claude-fake-large` | `gpt-fake-mini` |
| `order-extraction` | `gpt-fake-large` | `claude-fake-large` | não tem |
| `reply-suggestion` | `claude-fake-large` | `gpt-fake-large` | `gpt-fake-mini` |
| `topics-report` | `claude-fake-large` | `gpt-fake-large` | `gpt-fake-mini` |

Os primários são os mesmos da v1. Pôr tudo na OpenAI, que é mais barata, pouparia cerca de US$ 15 por mês: quase toda a diferença está nos 600 tokens de saída de cada sugestão, a US$ 5 a menos por milhão. Em troca, toda requisição de todas as features pagaria a espera do timeout quando a OpenAI travasse. Hoje só metade paga. Se o volume crescer e a conta mudar, é uma linha de configuração por capacidade.

## Consequências

- Cada feature troca de modelo, prazo e política sem afetar as outras.
- A configuração repete o mesmo modelo em várias capacidades. Âncoras YAML mantêm credencial e preço em um lugar só.
- Uma feature nova exige uma capacidade nova no gateway e na lista de modelos da chave da aplicação.

## Evidência

`gateway/config.yaml`, e a constante `CAPABILITY` de cada feature em `app/helpdesk/`. O roteiro "Troca de modelo" do README mostra o modelo mudando em `/admin/calls` sem reiniciar o `app`.
