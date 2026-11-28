# 06. Cache de respostas: chave e política

Origem: requisito 4 do [desafio](../challenge.md), INC-01 e INC-02.

## Objetivo

O cache só devolve uma resposta a quem a mesma resposta serve. A chave contém tudo de que a resposta depende, e o que não pode ser reaproveitado não entra no cache.

## Decisões

### A empresa faz parte da chave (INC-01)

- `answer_cache` e `semantic_cache` ganham a coluna `tenant_id`.
- Cache exato: a chave primária passa a incluir a empresa; leitura e escrita filtram por ela.
- Cache semântico: a busca do vizinho mais próximo é feita **dentro** da empresa (filtro na consulta, antes do `ORDER BY`), não filtrada depois.
- As funções de `cache.py` recebem `tenant_id` como parâmetro obrigatório, sem valor padrão.

### Resposta pessoal não é cacheada (INC-02)

Uma resposta sobre a situação do próprio colaborador depende de quem pergunta e do estado atual do `hr-fake`, que muda sem avisar a aplicação. Por isso:

- pergunta classificada como pessoal (`hr.is_personal`) **não lê** nenhum dos dois caches e **não grava** em nenhum deles;
- ela segue direto para `hr-fake`, busca e modelo, e sai com `origin: model`;
- a regra depende só da classificação da pergunta, não da presença do `X-Employee-Id`.

A alternativa de incluir o colaborador na chave foi descartada: resolveria o vazamento entre pessoas, mas não a resposta desatualizada quando o `hr-fake` muda.

A detecção de pergunta pessoal por palavras-chave continua como está (fora de escopo).

### O que continua cacheado

Pergunta de política: a mesma pergunta feita por outro colaborador da mesma empresa vem do cache exato; uma pergunta parecida, do semântico; nenhuma das duas gera chamada `answer` no provider.

## Critérios de aceite

Pela borda, em ambiente limpo:

- `tok-ana` pergunta `Qual o valor do vale-refeição?`; `tok-bruno` pergunta `qual é o valor do vale-refeição?` e recebe uma resposta sem `R$ 35,00` e sem o documento `vale-refeicao`.
- `tok-carlos` faz a mesma pergunta da Ana: `origin` de cache, `R$ 35,00`, nenhuma chamada `answer` nova em `/admin/calls`.
- `tok-ana` e `tok-carlos` perguntam `Quantos dias de férias eu tenho?`: 18 e 7 dias, ambas com `origin: model`.
- Depois de `PATCH` no `hr-fake` com `{"vacation_days": 5}` para `E002`, a próxima pergunta do Carlos devolve 5 dias.
- Os itens `INC-01` e `INC-02` da suíte passam; golden e não regressão continuam passando.
- `app/CHANGELOG.md` ganha a entrada da mudança.
