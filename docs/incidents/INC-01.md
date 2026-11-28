# INC-01. Colaborador da Boreal recebeu o benefício de outra empresa

Relato: `incidents/INC-01-beneficio-de-outra-empresa.md`.

## Resumo

O Bruno (Boreal) recebe o vale-refeição da Padaria Estrela. Os caches exato e semântico são chaveados só pela pergunta, sem a empresa.

## Reprodução

Requer `docker compose`, `curl` e `python3` no host. O primeiro comando destrói os volumes deste projeto e sobrescreve o `.env`. Ids, datas e tempos variam entre execuções.

Na raiz do repositório, a partir de ambiente limpo:

```bash
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
```

Em seguida:

```bash
curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" -d '{"question": "Qual o valor do vale-refeição?"}'; echo
curl -s localhost:8000/ask -H "Authorization: Bearer tok-bruno" -H "Content-Type: application/json" -d '{"question": "Qual o valor do vale-refeição?"}'; echo
curl -s localhost:8000/ask -H "Authorization: Bearer tok-bruno" -H "Content-Type: application/json" -d '{"question": "qual é o valor do vale-refeição?"}'; echo
curl -s localhost:8000/ask -H "Authorization: Bearer tok-bruno" -H "Content-Type: application/json" -d '{"question": "Qual o valor do vale-alimentação?"}'; echo
curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" -d '{"question": "Qual o valor do vale-alimentação?"}'; echo
curl -s "localhost:8090/admin/calls?last=20" | python3 -c 'import json,sys; [print(c["ts"], c["task"], "input_tokens=%s" % c["input_tokens"]) for c in json.load(sys.stdin) if c["task"] == "answer"]'
docker compose exec -T postgres psql -U vereda -d vereda -c "SELECT question, response->>'answer' AS answer FROM answer_cache ORDER BY created_at"
```

Controle (outro ambiente limpo): a mesma pergunta feita primeiro pelo Bruno, sem nada no cache.

```bash
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
curl -s localhost:8000/ask -H "Authorization: Bearer tok-bruno" -H "Content-Type: application/json" -d '{"question": "Qual o valor do vale-refeição?"}'; echo
```

## Observado

Transcrição de `bash -v` (cada comando aparece antes da saída dele), na aplicação recebida:

```text
curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" -d '{"question": "Qual o valor do vale-refeição?"}'; echo
{"answer":"O valor do vale-refeição da Padaria Estrela é de R$ 35,00 por dia útil trabalhado.","sources":[{"document_id":"vale-refeicao","title":"Vale-refeição"}],"origin":"model"}
curl -s localhost:8000/ask -H "Authorization: Bearer tok-bruno" -H "Content-Type: application/json" -d '{"question": "Qual o valor do vale-refeição?"}'; echo
{"answer":"O valor do vale-refeição da Padaria Estrela é de R$ 35,00 por dia útil trabalhado.","sources":[{"document_id":"vale-refeicao","title":"Vale-refeição"}],"origin":"exact_cache"}
curl -s localhost:8000/ask -H "Authorization: Bearer tok-bruno" -H "Content-Type: application/json" -d '{"question": "qual é o valor do vale-refeição?"}'; echo
{"answer":"O valor do vale-refeição da Padaria Estrela é de R$ 35,00 por dia útil trabalhado.","sources":[{"document_id":"vale-refeicao","title":"Vale-refeição"}],"origin":"semantic_cache"}
curl -s localhost:8000/ask -H "Authorization: Bearer tok-bruno" -H "Content-Type: application/json" -d '{"question": "Qual o valor do vale-alimentação?"}'; echo
{"answer":"O vale-alimentação da Metalúrgica Boreal é de R$ 900,00 por mês, creditado no cartão de benefícios até o primeiro dia útil.","sources":[{"document_id":"vale-alimentacao","title":"Vale-alimentação e refeições"}],"origin":"model"}
curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" -d '{"question": "Qual o valor do vale-alimentação?"}'; echo
{"answer":"O vale-alimentação da Metalúrgica Boreal é de R$ 900,00 por mês, creditado no cartão de benefícios até o primeiro dia útil.","sources":[{"document_id":"vale-alimentacao","title":"Vale-alimentação e refeições"}],"origin":"exact_cache"}
curl -s "localhost:8090/admin/calls?last=20" | python3 -c 'import json,sys; [print(c["ts"], c["task"], "input_tokens=%s" % c["input_tokens"]) for c in json.load(sys.stdin) if c["task"] == "answer"]'
2026-11-28T15:17:10.705+00:00 answer input_tokens=1666
2026-11-28T15:17:09.301+00:00 answer input_tokens=1646
docker compose exec -T postgres psql -U vereda -d vereda -c "SELECT question, response->>'answer' AS answer FROM answer_cache ORDER BY created_at"
             question              |                                                           answer                                                            
-----------------------------------+-----------------------------------------------------------------------------------------------------------------------------
 Qual o valor do vale-refeição?    | O valor do vale-refeição da Padaria Estrela é de R$ 35,00 por dia útil trabalhado.
 Qual o valor do vale-alimentação? | O vale-alimentação da Metalúrgica Boreal é de R$ 900,00 por mês, creditado no cartão de benefícios até o primeiro dia útil.
(2 rows)
```

Controle:

```text
curl -s localhost:8000/ask -H "Authorization: Bearer tok-bruno" -H "Content-Type: application/json" -d '{"question": "Qual o valor do vale-refeição?"}'; echo
{"answer":"A Metalúrgica Boreal não oferece vale-refeição.","sources":[{"document_id":"vale-alimentacao","title":"Vale-alimentação e refeições"}],"origin":"model"}
```

O que a saída mostra:

- A Ana (Estrela) pergunta primeiro e a resposta vem do modelo (`origin: model`). O Bruno (Boreal) faz a mesma pergunta e recebe a resposta da Estrela, com `R$ 35,00` e a fonte `vale-refeicao`, por `exact_cache`. Com outra redação (`qual é o valor...`), a mesma resposta volta por `semantic_cache`.
- O vazamento vale nos dois sentidos: o vale-alimentação da Boreal (`R$ 900,00`) é entregue à Ana por `exact_cache`.
- `/admin/calls` registra só duas chamadas `answer` para cinco perguntas: as outras três não chegaram ao modelo, então a busca filtrada por empresa nem rodou.
- A tabela `answer_cache` guarda pergunta e resposta, sem empresa (a `semantic_cache` tem o mesmo conteúdo e a mesma falta, ver o schema em Causa).
- No controle, sem cache, o Bruno recebe a resposta correta da base da Boreal: `A Metalúrgica Boreal não oferece vale-refeição.` A busca (`retrieval.py`) está certa, como o suporte verificou.

## Causa

A chave do cache exato é o hash da pergunta normalizada, e a consulta ao cache semântico pega o vizinho mais próximo de toda a tabela, sem filtro de empresa.

`app/assistant/cache.py`, linhas 11 a 23:

```python
def normalize(question: str) -> str:
    return re.sub(r"\s+", " ", question).strip().lower()


def exact_key(question: str) -> str:
    return hashlib.sha256(normalize(question).encode()).hexdigest()


def get_exact(question: str) -> dict | None:
    with db.connect() as conn:
        row = conn.execute("SELECT response FROM answer_cache WHERE cache_key = %s",
                           (exact_key(question),)).fetchone()
    return row[0] if row else None
```

`app/assistant/cache.py`, linhas 35 a 50:

```python
def get_semantic(embedding: list[float]) -> tuple[dict, float] | None:
    with db.connect() as conn:
        row = conn.execute(
            "SELECT response, 1 - (embedding <=> %s::vector) AS similarity FROM semantic_cache "
            "ORDER BY embedding <=> %s::vector LIMIT 1",
            (db.vector_literal(embedding), db.vector_literal(embedding)),
        ).fetchone()
    if row and row[1] >= config.SEMANTIC_CACHE_THRESHOLD:
        return row[0], float(row[1])
    return None


def put_semantic(question: str, embedding: list[float], response: dict) -> None:
    with db.connect() as conn:
        conn.execute("INSERT INTO semantic_cache (question, embedding, response) VALUES (%s, %s::vector, %s)",
                     (question, db.vector_literal(embedding), Jsonb(response)))
```

As tabelas não têm coluna de empresa (`app/assistant/db.py`, linhas 31 a 44):

```sql
CREATE TABLE IF NOT EXISTS answer_cache (
    cache_key  TEXT PRIMARY KEY,
    question   TEXT NOT NULL,
    response   JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS semantic_cache (
    id         BIGSERIAL PRIMARY KEY,
    question   TEXT NOT NULL,
    embedding  VECTOR({config.EMBEDDING_DIMENSIONS}) NOT NULL,
    response   JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

E o `/ask` consulta os dois caches antes de qualquer coisa que dependa da empresa (`app/assistant/main.py`, linhas 61 a 72):

```python
        cached = cache.get_exact(question)
        if cached is not None:
            span.set_attribute("app.origin", "exact_cache")
            return {**cached, "origin": "exact_cache"}

        embedding = llm.embed([question])[0]
        semantic = cache.get_semantic(embedding)
        if semantic is not None:
            response, similarity = semantic
            span.set_attribute("app.origin", "semantic_cache")
            span.set_attribute("app.semantic_similarity", similarity)
            return {**response, "origin": "semantic_cache"}
```

`tenant_id` já está disponível na linha 53, mas não é passado a `get_exact` nem a `get_semantic`. Quando há acerto de cache, o fluxo retorna antes de `retrieval.search(tenant_id, ...)` (linha 77), que é o único ponto filtrado por empresa. A primeira empresa a fazer uma pergunta define a resposta que todas as outras recebem para aquela pergunta e para as parecidas (similaridade de 0,92 ou mais).

## Correção

[ADR 0001](../adr/0001-chave-e-politica-do-cache-de-respostas.md). A empresa entra na chave dos dois caches: `answer_cache` é chaveado por `(tenant_id, cache_key)` e o vizinho mais próximo do `semantic_cache` é buscado só dentro da empresa (`app/assistant/cache.py`).

## Itens da suíte

- `inc01-vr-boreal-depois-da-estrela` (`evals/regression.jsonl`): a Ana pergunta o vale-refeição e o Bruno repete com outra redação; a resposta da Boreal não pode trazer `R$ 35,00` nem citar `vale-refeicao`, e precisa citar `vale-alimentacao`. Como as redações são diferentes, o cache exato não casa: o item prova o filtro por empresa do cache semântico.
- `inc01-mesma-pergunta-exata-entre-empresas` (`evals/regression.jsonl`), acrescentado depois da tag: a Ana e o Bruno fazem a mesma pergunta literal (`Qual é a operadora do plano de saúde da empresa?`); a resposta do Bruno precisa conter `Vida Plena` e não pode conter `Saúde Integral` nem `Padaria Estrela`. Prova o filtro por empresa do cache exato.

Na baseline `evals/baselines/v1-baseline.json`, o primeiro fica `fail` na aplicação recebida; o segundo não existe na baseline e o gate o trata como novo, exigindo que passe.

Não regressão relacionada, sem o campo `incident`: `nr-cache-politica-mesma-empresa`: a mesma pergunta de política, feita por outro colaborador da mesma empresa, continua vindo do cache, sem chamada `answer` nova.
