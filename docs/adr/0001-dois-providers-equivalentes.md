# 0001. Exigir dois providers equivalentes para toda IA em produção

- Status: aceita
- Data: 2026-12-16
- Nível: corporativa

## Contexto

Na última instabilidade de um provider, metade do helpdesk parou junto. O diagnóstico reproduziu o caso: com a Anthropic em `error_500`, F2 e F3 devolvem `500`; com a OpenAI, caem F1 e F4. Cada feature depende de um único fornecedor, e nenhum ajuste de código resolve isso sem um segundo contrato.

Os dois fornecedores que a empresa já usa têm modelos `large` com a mesma saída para a mesma entrada. Em 300 classificações, 300 extrações, 10 sugestões e 3 lotes de temas, não houve nenhuma diferença entre eles ([resumo](../evidence/models/summary.json)).

## Opções consideradas

1. Um provider só. Um contrato a menos, e a indisponibilidade dele vira a nossa.
2. Dois providers, com uma feature fixa em cada um. É a situação herdada: dois contratos, sem redundância.
3. Dois providers aceitos pela empresa, com todo uso de IA capaz de rodar em qualquer um dos dois.

## Decisão

Opção 3. A empresa aceita OpenAI e Anthropic, e nenhuma feature com IA vai para produção sem um destino equivalente no outro provider. Um fornecedor novo só entra depois de passar pela mesma comparação de saídas.

A decisão é corporativa porque envolve contrato, orçamento e aprovação do uso de dados de clientes por dois fornecedores. Ela deve durar mais que qualquer escolha de modelo ou de gateway.

## Consequências

- A queda de um provider deixa de derrubar o atendimento.
- Dois contratos e duas credenciais para manter, e os dois fornecedores recebem texto de clientes.
- A equivalência precisa ser conferida de novo quando um provider mudar de modelo. Para isso existe o `scripts/compare_models.py`.

## Evidência

Em `gateway/config.yaml`, toda capacidade tem um `.fallback` no outro provider. Os testes `*_falls_back_to_the_other_provider`, em `tests/behavior/test_resilience.py`, derrubam o primário de cada feature.
