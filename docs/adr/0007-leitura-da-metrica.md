# 0007. Ler a Main Sequence como indicação de onde olhar

- Status: aceita
- Data: 2026-12-16
- Nível: software

## Contexto

A medição da v1 pôs três componentes na zona de dor: `config` (D 1,00), `schemas` (D 1,00) e `llm` (D 0,80). Os três são concretos e muito importados, mas mudam por motivos bem diferentes. `config` e `llm` mudam com modelo, chave, provider e formato de API, e arrastam seis e quatro componentes. `schemas` são os tipos de entrada e saída do contrato.

## Opções consideradas

1. Tirar todos da zona, inclusive `schemas`, com interfaces para os tipos. A métrica melhora, e o código ganha uma abstração que ninguém vai implementar de outro jeito.
2. Tratar a zona de dor como sugestão, sem critério de pronto.
3. Corrigir o que é volátil e declarar como exceção o que é estável por natureza.

## Decisão

Opção 3. O critério de pronto é: nenhum componente na zona de dor (A < 0,5, I < 0,5 e D ≥ 0,5), fora as exceções declaradas aqui.

**Única exceção: `schemas`.** Ele só tem tipos de valor, sem comportamento e sem dependência de outro componente. Muda quando o contrato do helpdesk muda, e nesse caso as features mudariam de qualquer forma. Da v1 até a `main`, a única alteração foi a saída de `ReplySuggestion`, quando a F2 virou streaming.

O que mudou nos outros dois:

- `llm` deu lugar a `ports`, com os contratos, e `gateway`, com o cliente. As features dependem de `ports`, e só o `main` conhece `gateway`.
- `config` deixou de existir. URL, chave e caminho do arquivo são lidos no `main`, que monta a aplicação. Nome de capacidade, prazo e tamanho de lote ficam na feature que os usa. Nenhum desses valores era compartilhado de verdade.

`gateway` e `tickets` ficam com I 0,50 e D 0,50, no limite da zona e fora dela. São adaptadores concretos com um único importador, o `main`, então o custo de mudar qualquer um dos dois não se espalha.

## Consequências

- Mudança de provider, de chave ou de formato de API não chega às features.
- Um valor comum a duas features, como o prazo de 12 s de F1 e F4, aparece nas duas. Elas podem divergir sem afetar uma à outra.
- A métrica não enxerga o acoplamento fora dos imports. O nome da capacidade, por exemplo, liga a aplicação ao `gateway/config.yaml`, e quem protege essa ligação são os testes de comportamento.

## Evidência

`metrics/results/`, com o CSV e o gráfico das três versões. Para medir de novo: `python3 metrics/measure.py app/helpdesk --name main`.
