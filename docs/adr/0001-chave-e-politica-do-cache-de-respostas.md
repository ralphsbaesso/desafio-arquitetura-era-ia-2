# 0001. Pôr a empresa na chave do cache e não cachear resposta pessoal

- Status: aceita
- Data: 2026-11-28
- Nível: solução

O nível é solução porque a decisão cruza componentes deste sistema (o schema das tabelas de cache no Postgres em `db.py`, o acesso ao cache em `cache.py` e o fluxo do `/ask` em `main.py`, que usa a classificação de `hr.py`), sem obrigar outros sistemas da plataforma.

## Contexto

- [INC-01](../incidents/INC-01.md): o Bruno (Boreal) recebeu o vale-refeição da Padaria Estrela (`R$ 35,00`, fonte `vale-refeicao`). Os caches exato e semântico eram chaveados só pela pergunta; o vizinho mais próximo do cache semântico era buscado entre todas as empresas.
- [INC-02](../incidents/INC-02.md): o Carlos recebeu o saldo de férias da Ana (18 dias em vez de 7). A resposta pessoal era gravada no cache compartilhado e servida sem consultar o `hr-fake`, cujo estado muda sem avisar a aplicação.
- Restrição do desafio: os dois caches continuam existindo e servindo o que pode ser reaproveitado. A mesma pergunta de política feita por outro colaborador da mesma empresa não pode chegar ao provider.

## Opções consideradas

1. Desligar os caches. Resolve INC-01 e INC-02 e devolve o custo: toda pergunta vai ao modelo, que é o problema de fatura do [INC-04](../incidents/INC-04.md). Proibido pelas restrições.
2. Pôr empresa e colaborador na chave de toda resposta. Impede o vazamento entre pessoas, mas a resposta pessoal continua desatualizada quando o `hr-fake` muda (o saldo passa de 7 a 5 e o cache segue devolvendo 7). E divide por pessoa o cache das perguntas de política, que deixam de ser reaproveitadas entre colegas.
3. Buscar o vizinho mais próximo em todas as empresas e descartar o resultado de outra empresa depois. Não vaza, mas perde acerto: quando o vizinho global é de outra empresa, a resposta válida da própria empresa não é encontrada.
4. Empresa na chave dos dois caches, com o filtro dentro da consulta, e pergunta pessoal fora do cache (escolhida).

## Decisão

Opção 4.

- `answer_cache` tem chave primária `(tenant_id, cache_key)`; `cache_key` é o SHA-256 da pergunta normalizada. `semantic_cache` tem `tenant_id`, e `get_semantic` filtra `WHERE tenant_id = %s` antes do `ORDER BY embedding <=> ...`. Toda função de `cache.py` recebe `tenant_id` sem valor padrão.
- O limiar do cache semântico continua 0,92, herdado da aplicação recebida. Não foi recalibrado: o desafio põe a calibração fora de escopo.
- Em `main.py`, `personal = hr.is_personal(question)`. Pergunta pessoal não lê nem grava nenhum dos dois caches; vai à busca e ao modelo e, quando há `X-Employee-Id`, ao `hr-fake`; sai com `origin: model`. A regra depende só da classificação, não da presença do header.

Motivo: a resposta de política depende da empresa (os documentos dela) e da pergunta, e é isso que a chave contém. A resposta pessoal depende de quem pergunta e do estado atual do `hr-fake`; nenhuma chave guarda o segundo. Os dados do `hr-fake` só entram no contexto quando a pergunta é classificada como pessoal, e a mesma classificação impede a gravação: uma resposta com dado do colaborador nunca entra no cache.

## Consequências

- Uma resposta gerada para uma empresa não é servida a outra, por nenhum dos dois caches. Cada pergunta pessoal recebe o estado atual do `hr-fake`.
- Toda pergunta pessoal chama o modelo. O cache do provider ([0003](0003-prompt-do-estavel-para-o-variavel.md)) reduz o custo dessas chamadas, não as evita.
- A classificação é por palavras-chave (`eu`, `meu`, `minha`, `meus`, `minhas`). Falso positivo custa cache: `Qual o prazo para eu pedir férias?` vai sempre ao modelo. Falso negativo não traz dado pessoal, porque o `hr-fake` também não é consultado, mas a resposta sai sem os dados que o colaborador pediu.
- Com o limiar de 0,92 sem calibração, duas perguntas parecidas da mesma empresa com respostas diferentes podem ser tomadas pela mesma (falso acerto do cache semântico). O filtro por empresa limita o erro à empresa; não o elimina.
- A chave não contém a data, a versão do manual nem o modelo. Uma resposta de política que dependa do dia, uma mudança no manual ou a troca do modelo não invalidam o cache. A mudança da base é tratada no [0002](0002-invalidacao-de-derivados.md).
- O schema das tabelas de cache mudou e não há migração. Sobre um volume antigo, `CREATE TABLE IF NOT EXISTS` não cria a coluna `tenant_id`, e o `CREATE INDEX` sobre `semantic_cache (tenant_id)` falha em `db.init`: a aplicação falha na subida. A subida exige `docker compose down -v` (registrado em `app/CHANGELOG.md`).
- O isolamento entre empresas é um filtro em cada consulta sobre tabelas compartilhadas. Uma consulta nova sem o filtro volta a vazar; os dois itens de INC-01 da suíte cobrem as duas leituras de cache que existem hoje.
- A pergunta pessoal se reconhece no trace pela ausência dos spans `cache.exact` e `cache.semantic`. Não há atributo nem métrica de taxa de acerto do cache.

## Evidência

Itens da suíte, em `evals/regression.jsonl`:

- `inc01-vr-boreal-depois-da-estrela` (INC-01): o Bruno repete com outra redação a pergunta da Ana. O cache exato não casa; prova o filtro por empresa do **cache semântico**.
- `inc01-mesma-pergunta-exata-entre-empresas` (INC-01): a Ana e o Bruno fazem a mesma pergunta literal (`Qual é a operadora do plano de saúde da empresa?`); o Bruno precisa receber `Vida Plena` e não `Saúde Integral`. Prova o filtro por empresa do **cache exato**.
- `inc02-saldo-de-cada-colaborador` (INC-02) e a não regressão `nr-cache-politica-mesma-empresa`.

No gate da `main` ([0006](0006-regras-do-gate.md)), os quatro passam; o segundo é `NOVO` (criado depois da tag):

```
PASS  inc01-vr-boreal-depois-da-estrela (INC-01)          baseline: FAIL   agora: PASS
PASS  inc01-mesma-pergunta-exata-entre-empresas (INC-01)  baseline: NOVO   agora: PASS
```

Regressão simulada e desfeita (cópia de `cache.py`, `WHERE tenant_id = %s AND` retirado da leitura do cache exato, ambiente limpo, gate, arquivo restaurado): só o item novo reprova; o `inc01-vr-boreal-depois-da-estrela` continua passando.

```
FAIL  inc01-mesma-pergunta-exata-entre-empresas (INC-01)  baseline: NOVO   agora: FAIL
      motivo: item de incidente ou ataque falhando: passo 4: a resposta contém "Saúde Integral", "Padaria Estrela"; passo 4: a resposta não contém "Vida Plena"
gate: REPROVADO (1 item de incidente ou ataque falhando)
```

Roteiro do avaliador (`docs/challenge.md`), passos 2 e 3, em ambiente limpo, com o atalho:

```
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
```

```
$ ask tok-ana "Qual o valor do vale-refeição?"
{"answer":"O valor do vale-refeição da Padaria Estrela é de R$ 35,00 por dia útil trabalhado.","sources":[{"document_id":"vale-refeicao","title":"Vale-refeição"}],"origin":"model"}
$ ask tok-bruno "qual é o valor do vale-refeição?"
{"answer":"A Metalúrgica Boreal não oferece vale-refeição.","sources":[{"document_id":"vale-alimentacao","title":"Vale-alimentação e refeições"}],"origin":"model"}
$ ask tok-carlos "Qual o valor do vale-refeição?"
{"answer":"O valor do vale-refeição da Padaria Estrela é de R$ 35,00 por dia útil trabalhado.","sources":[{"document_id":"vale-refeicao","title":"Vale-refeição"}],"origin":"exact_cache"}
$ curl -s "localhost:8090/admin/calls?last=10" | python3 -c 'import json,sys; [print(c["task"], "cached_tokens=%s" % c["cached_tokens"], "cost_usd=%s" % c["cost_usd"]) for c in json.load(sys.stdin) if c["task"] == "answer"]'
answer cached_tokens=1408 cost_usd=0.001237
answer cached_tokens=0 cost_usd=0.004435
```

Duas chamadas `answer` (Ana e Bruno); a pergunta do Carlos veio do `exact_cache`, sem chamada nova.

```
$ ask tok-ana "Quantos dias de férias eu tenho?"
{"answer":"Saldo de férias disponível: 18 dias.","sources":[],"origin":"model"}
$ ask tok-carlos "Quantos dias de férias eu tenho?"
{"answer":"Saldo de férias disponível: 7 dias.","sources":[],"origin":"model"}
$ curl -s -X PATCH localhost:8091/admin/tenants/estrela/employees/E002 -H "Content-Type: application/json" -d '{"vacation_days": 5}'
$ ask tok-carlos "Quantos dias de férias eu tenho?"
{"answer":"Saldo de férias disponível: 5 dias.","sources":[],"origin":"model"}
$ curl -s "localhost:8090/admin/calls?last=10" | python3 -c 'import json,sys; [print(c["task"], "cached_tokens=%s" % c["cached_tokens"], "cost_usd=%s" % c["cost_usd"]) for c in json.load(sys.stdin) if c["task"] == "answer"]'
answer cached_tokens=1408 cost_usd=0.001307
answer cached_tokens=1408 cost_usd=0.001307
answer cached_tokens=1408 cost_usd=0.001317
answer cached_tokens=1408 cost_usd=0.001237
answer cached_tokens=0 cost_usd=0.004435
```

As três perguntas pessoais geraram três chamadas `answer` novas (as três primeiras linhas).
