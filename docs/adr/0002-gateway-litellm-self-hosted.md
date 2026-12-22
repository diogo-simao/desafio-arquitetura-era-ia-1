# 0002. Colocar o LiteLLM Proxy entre a aplicação e os providers

- Status: aceita
- Data: 2026-12-16
- Nível: solução

## Contexto

Na v1, a aplicação conhece dois SDKs, dois formatos de API, duas chaves e o nome de cada modelo. Trocar um modelo exige mudar código e reconstruir a imagem, e não há onde pôr limite de gasto, retry ou fallback sem repetir em cada serviço que usar IA. Essa dependência aparece na métrica: `config` e `llm` estão na zona de dor.

O gateway precisa rodar localmente, porque o ambiente sobe sem serviço externo.

## Opções consideradas

1. Uma biblioteca interna com as regras. Não cria serviço, mas cada aplicação continua com as chaves dos providers, e trocar modelo continua sendo deploy.
2. Um gateway próprio. Controle total, e mais um produto para manter: tradução de formatos, streaming, contagem de custo.
3. LiteLLM Proxy. Já traduz os dois formatos, tem chave virtual, orçamento, limite, retry e fallback. Custa uma dependência grande e um banco de dados.

## Decisão

Opção 3, na versão fixa `v1.102.1`, como serviço `gateway`. Ele fica entre a aplicação e os providers, e a aplicação fala com ele no formato Chat Completions, pelo SDK `openai`.

O que mora em cada lado:

| No gateway | Na aplicação |
|---|---|
| Modelo físico, credencial e preço | Nome da capacidade |
| Timeout por tentativa, retry e fallback | Prazo total da feature |
| Orçamento e limite de requisições | Tradução da falha para o cliente (`503`, evento `error`, `failed`) |

O SDK da aplicação tem `max_retries=0`. Com os 2 retries padrão dele, uma falha total repetiria toda a cadeia do gateway três vezes.

## Consequências

- Trocar modelo, preço ou limite passa a ser mudança de configuração, com reinício só do gateway.
- O gateway vira um ponto único de falha. Enquanto ele reinicia, as features respondem `503`. Em produção, ele precisa de mais de uma réplica.
- São mais cerca de 500 MB de memória, medidos na subida, e um banco para operar ([0008](0008-postgres-do-gateway.md)).
- A imagem precisa ser atualizada com os testes de comportamento rodando, porque parte do que exigimos depende de como essa versão trata erro. Um exemplo é o fallback em streaming: ela troca de destino só antes do primeiro trecho e, depois dele, devolve o erro, que é o que a F2 precisa.

## Evidência

`grep -rE "gpt-fake|claude-fake" app/` não retorna nada. O único componente que fala com o gateway é `app/helpdesk/gateway.py`.
