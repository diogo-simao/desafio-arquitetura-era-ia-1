# 0008. Adicionar um Postgres para as chaves do gateway

- Status: aceita
- Data: 2026-12-16
- Nível: solução

## Contexto

O requisito de governança pede uma chave com orçamento e uma com limite de requisições. No LiteLLM, as duas são chaves virtuais, e chave virtual exige um banco Postgres. O gasto acumulado também precisa sobreviver ao reinício do gateway: se ele zerasse, trocar um modelo devolveria o orçamento do mês.

## Opções consideradas

1. Só a chave mestra, sem banco. Não há orçamento nem limite por chave, e a aplicação receberia a credencial de administração.
2. Autenticação customizada em Python dentro do gateway, com os limites em memória. Dispensa o banco, perde o gasto a cada reinício e passa a ser código nosso num ponto sensível.
3. Um Postgres dedicado ao gateway.

## Decisão

Opção 3: o serviço `gateway-db`, com volume próprio. Só o gateway fala com ele, e a porta não é publicada. A aplicação não usa banco, e as tarefas do relatório ficam em memória ([0004](0004-modo-de-execucao.md)).

As chaves são criadas pelo próprio gateway na subida, a partir de `gateway/keys.yaml`, sem passo manual e sem um serviço a mais. O healthcheck do gateway só passa depois que elas existem, então o `--wait` garante que a aplicação já sobe com a chave válida.

## Consequências

- O gasto e as chaves sobrevivem ao reinício e à recriação do gateway.
- Há mais um serviço com estado. Se ele se perder, as chaves voltam na próxima subida, e o que some é o gasto acumulado do período.
- `docker compose down -v` apaga o volume e zera os orçamentos.

## Evidência

`docker compose logs gateway | grep Chave` mostra as três chaves sendo criadas na primeira subida e atualizadas nas seguintes.
