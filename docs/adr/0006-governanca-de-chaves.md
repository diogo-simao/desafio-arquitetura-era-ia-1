# 0006. Dar à aplicação uma chave própria, com orçamento e limite

- Status: aceita
- Data: 2026-12-16
- Nível: solução

## Contexto

Na v1, as chaves dos providers ficam no ambiente da aplicação, sem teto de gasto. Um laço com defeito ou um vazamento só apareceria na fatura. O relatório do mês mostrou como isso acontece: a borda devolve `504`, o usuário tenta de novo, e cada tentativa paga o mês inteiro outra vez.

## Opções consideradas

1. A aplicação usa a chave mestra do gateway. É simples, e quem a tiver pode criar chaves e mudar limites.
2. Uma chave virtual por feature. Separa o gasto por feature, com quatro segredos para distribuir na mesma aplicação.
3. Uma chave virtual por aplicação, restrita às capacidades dela, com orçamento e limite.

## Decisão

Opção 3, declarada em `gateway/keys.yaml`.

| Chave | Orçamento (30 dias) | Requisições por minuto | Capacidades |
|---|---|---|---|
| `helpdesk` | US$ 100 | 600 | as quatro |
| `demo-orcamento` | US$ 0,0001 | sem limite | `ticket-classification` |
| `demo-limite` | sem limite | 2 | `ticket-classification` |

A conta do orçamento, com os preços do provider simulado e um mês de 5.000 tickets, passando uma vez por cada feature:

| Feature | Custo no mês |
|---|---|
| F1 e F4 | US$ 2,30 |
| F2 | US$ 46 |
| F3 | US$ 0,85 |

São cerca de US$ 49, quase tudo na saída longa da F2. O teto de US$ 100 dá o dobro de folga, o que cobre um mês atípico ou alguns relatórios repetidos. O limite de 600 por minuto fica bem acima do uso normal (um mês tem 5.000 tickets) e só segura um laço com defeito.

As duas chaves `demo` usam os mesmos mecanismos com valores que estouram em poucas chamadas, para o roteiro de governança não precisar gastar US$ 100.

## Consequências

- A aplicação não consegue chamar um modelo físico nem um destino de fallback diretamente, e não tem acesso de administração.
- Quando o teto estoura, as quatro features param com falha explícita até o período virar ou alguém subir o limite. Um relatório descontrolado pode consumir o orçamento das outras. Com uma chave só, aceitamos esse risco.
- O orçamento é conferido com o gasto já registrado. A chamada que cruza o teto passa, e a seguinte é recusada.
- Os preços do `gateway/config.yaml` precisam acompanhar os do provider. Um preço zerado desliga o orçamento sem aviso.

## Evidência

O roteiro de governança do README e `tests/behavior/test_governance.py`: a requisição recusada não aumenta o número de chamadas em `/admin/calls`.
