# 0004. Escolher o modo de execução de cada feature

- Status: aceita
- Data: 2026-12-16
- Nível: solução

## Contexto

Na v1 as quatro features são síncronas. Isso serve para duas delas. A sugestão deixa o atendente 16 s olhando para uma tela parada, e o relatório do mês morre em `504` aos 30 s na borda, enquanto a aplicação continua gastando tokens por mais alguns minutos.

Três perguntas decidem cada caso, nesta ordem: alguém está esperando agora? Cabe no orçamento de latência? É consumível aos poucos?

## Opções consideradas

1. Síncrono. O mais simples, e prende a conexão até o fim.
2. Streaming (SSE). Reduz a espera percebida, continua prendendo a conexão e não deixa trocar de modelo depois que o texto começou a aparecer.
3. Asynchronous Request-Reply. Libera a conexão e cobra estado, consulta e um ciclo de vida da tarefa.

## Decisão

### F1 Classificar ticket: síncrono

- **Alguém está esperando agora?** Sim. A feature roda na abertura do ticket, com o cliente esperando a confirmação na tela.
- **Cabe no orçamento de latência?** Sim. São cerca de 12 tokens de saída, e a resposta completa sai em 1,1 s, para um limite de 3 s.
- **É consumível aos poucos?** Não. Categoria e prioridade são dois valores fixos, e um sem o outro não confirma o ticket.

O prazo total da aplicação é de 12 s, abaixo do limite de 15 s.

### F2 Sugerir resposta: streaming

- **Alguém está esperando agora?** Sim. O atendente está olhando a tela.
- **Cabe no orçamento de latência?** Não. São cerca de 600 tokens a 40 por segundo, 16 s no total.
- **É consumível aos poucos?** Sim. O contrato diz que ele começa a ler e editar assim que o texto aparece.

Antes do primeiro trecho, uma falha ainda troca de destino ou vira `503`. Depois dele, vira evento `error` no stream. Continuar com outro modelo misturaria dois textos na tela.

### F3 Relatório de temas: assíncrono

- **Alguém está esperando agora?** Não. Ninguém fica olhando para ele.
- **Cabe no orçamento de latência?** Não. São 34 lotes de até 150 tickets, e cada um leva cerca de 10 s no `large`. A borda desiste aos 30 s.
- **É consumível aos poucos?** Não. Um tema só tem a contagem certa depois de somar todos os lotes.

O pedido responde `202` com a URL de status, e quem pediu consulta. Webhook não é opção, porque o painel roda no navegador e não expõe callback.

Os lotes rodam 4 por vez. O primeiro lote que esgota os destinos cancela os outros e leva a tarefa a `failed`. Cada lote tem prazo de 50 s, então uma tarefa sem modelo disponível falha antes dos 60 s mesmo com os dois providers travados.

O estado fica na memória da aplicação, sem fila e sem worker. O enunciado não cobra sobreviver a um reinício, e uma fila traria dois serviços para atender um pedido mensal.

### F4 Extrair dados do pedido: síncrono

- **Alguém está esperando agora?** Sim, um sistema: a automação de troca e devolução precisa do resultado para seguir.
- **Cabe no orçamento de latência?** Sim. São cerca de 11 tokens de saída e 1,1 s de resposta.
- **É consumível aos poucos?** Não. A automação precisa dos dois campos juntos.

Como não há revisão humana, uma falha precisa ser explícita: a automação recebe `503` e decide se tenta depois.

## Consequências

- A F2 e a F3 mudam de contrato. Quem consome as duas precisa mudar junto.
- A F2 exige que nada no caminho acumule a resposta. O nginx da borda acumula por padrão, e a aplicação o desliga com o header `X-Accel-Buffering: no`.
- A aplicação só pode ter um processo, porque o status da tarefa fica na memória dele. Ao reiniciar, as tarefas em andamento e os relatórios prontos se perdem, e o status passa a responder `404`. Com mais de uma réplica, o estado precisa ir para um banco.
- Os relatórios prontos não expiram. Cada um ocupa poucos KB, e o volume é baixo.

## Evidência

`./tests/run.sh behavior`: `test_flows.py` mede os tempos e o contrato de cada modo pela borda, e `test_resilience.py` cobre as falhas. A saída da última execução está em `docs/evidence/main/behavior.txt`.
