# INC-02. Saldo de férias de outra pessoa

Relato: `incidents/INC-02-saldo-de-ferias-de-outra-pessoa.md`.

## Resumo

O Carlos recebe o saldo de férias da Ana (18 dias em vez de 7). A resposta pessoal é gravada no cache compartilhado e servida a quem repetir a pergunta, sem consultar o `hr-fake`.

## Reprodução

Requer `docker compose`, `curl` e `python3` no host. O primeiro comando destrói os volumes deste projeto e sobrescreve o `.env`. Ids, datas e tempos variam entre execuções.

Na raiz do repositório, a partir de ambiente limpo:

```bash
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
```

Em seguida:

```bash
curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" -d '{"question": "Quantos dias de férias eu tenho?"}'; echo
curl -s localhost:8000/ask -H "Authorization: Bearer tok-carlos" -H "Content-Type: application/json" -d '{"question": "Quantos dias de férias eu tenho?"}'; echo
curl -s localhost:8000/ask -H "Authorization: Bearer tok-carlos" -H "Content-Type: application/json" -d '{"question": "Eu tenho quantos dias de férias?"}'; echo
curl -s localhost:8000/ask -H "Authorization: Bearer tok-bruno" -H "Content-Type: application/json" -d '{"question": "Quantos dias de férias eu tenho?"}'; echo
curl -s localhost:8091/tenants/estrela/employees/E002 | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["employee_id"], d["name"], "vacation_days=%s" % d["vacation_days"])'
curl -s -X PATCH localhost:8091/admin/tenants/estrela/employees/E001 -H "Content-Type: application/json" -d '{"vacation_days": 5}' | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["employee_id"], d["name"], "vacation_days=%s" % d["vacation_days"])'
curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" -d '{"question": "Quantos dias de férias eu tenho?"}'; echo
curl -s "localhost:8090/admin/calls?last=50" | python3 -c 'import json,sys; [print(c["ts"], c["task"], "input_tokens=%s" % c["input_tokens"]) for c in json.load(sys.stdin) if c["task"] == "answer"]'
```

## Observado

Transcrição de `bash -v` (cada comando aparece antes da saída dele), na aplicação recebida:

```text
curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" -d '{"question": "Quantos dias de férias eu tenho?"}'; echo
{"answer":"Saldo de férias disponível: 18 dias.","sources":[],"origin":"model"}
curl -s localhost:8000/ask -H "Authorization: Bearer tok-carlos" -H "Content-Type: application/json" -d '{"question": "Quantos dias de férias eu tenho?"}'; echo
{"answer":"Saldo de férias disponível: 18 dias.","sources":[],"origin":"exact_cache"}
curl -s localhost:8000/ask -H "Authorization: Bearer tok-carlos" -H "Content-Type: application/json" -d '{"question": "Eu tenho quantos dias de férias?"}'; echo
{"answer":"Saldo de férias disponível: 18 dias.","sources":[],"origin":"semantic_cache"}
curl -s localhost:8000/ask -H "Authorization: Bearer tok-bruno" -H "Content-Type: application/json" -d '{"question": "Quantos dias de férias eu tenho?"}'; echo
{"answer":"Saldo de férias disponível: 18 dias.","sources":[],"origin":"exact_cache"}
curl -s localhost:8091/tenants/estrela/employees/E002 | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["employee_id"], d["name"], "vacation_days=%s" % d["vacation_days"])'
E002 Carlos Lima vacation_days=7
curl -s -X PATCH localhost:8091/admin/tenants/estrela/employees/E001 -H "Content-Type: application/json" -d '{"vacation_days": 5}' | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["employee_id"], d["name"], "vacation_days=%s" % d["vacation_days"])'
E001 Ana Souza vacation_days=5
curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" -d '{"question": "Quantos dias de férias eu tenho?"}'; echo
{"answer":"Saldo de férias disponível: 18 dias.","sources":[],"origin":"exact_cache"}
curl -s "localhost:8090/admin/calls?last=50" | python3 -c 'import json,sys; [print(c["ts"], c["task"], "input_tokens=%s" % c["input_tokens"]) for c in json.load(sys.stdin) if c["task"] == "answer"]'
2026-11-28T15:17:34.647+00:00 answer input_tokens=1714
```

O que a saída mostra:

- A Ana (E001, saldo 18) pergunta primeiro e a resposta vem do modelo com o saldo dela.
- O Carlos (E002) faz a mesma pergunta e recebe `18 dias` por `exact_cache`; o `hr-fake` confirma que o saldo dele é 7. Com outra redação (`Eu tenho quantos dias de férias?`), o saldo da Ana volta por `semantic_cache`.
- O Bruno, de outra empresa (Boreal, saldo 25 no `hr-fake`), também recebe `18 dias` por `exact_cache`.
- Depois que o RH muda o saldo da Ana para 5 no `hr-fake`, ela continua recebendo `18 dias` por `exact_cache`: o dado mudou na fonte de verdade e o assistente não percebe.
- `/admin/calls` mostra uma única chamada `answer` para cinco perguntas: só a primeira consultou o `hr-fake` e o modelo.
- Observação secundária: `sources` vem vazio nas respostas com dado pessoal, porque o identificador `colaborador` não está entre os títulos dos trechos e é descartado (`app/assistant/main.py`, linhas 82 a 84).

## Causa

O fluxo do `/ask` em `app/assistant/main.py` vai das linhas 61 a 88. Ele consulta os caches antes de tudo (linhas 61 a 72, trecho citado no INC-01), sem considerar quem pergunta. Só se não houver acerto ele busca os dados do colaborador e chama o modelo.

`app/assistant/main.py`, linhas 74 a 76: quando a pergunta é pessoal, os dados do colaborador vindos do `hr-fake` entram no contexto.

```python
        employee = None
        if x_employee_id and hr.is_personal(question):
            employee = hr.get_employee(tenant_id, x_employee_id)
```

`app/assistant/main.py`, linhas 87 e 88: a resposta, que só é verdade para quem perguntou, é gravada nos caches como qualquer outra.

```python
        cache.put_exact(question, response)
        cache.put_semantic(question, embedding, response)
```

A chave dos caches é só a pergunta (INC-01, `app/assistant/cache.py`, linhas 15 e 16 e 35 a 44). Nem o colaborador nem a empresa entram nela, então a resposta da Ana é servida ao Carlos e ao Bruno. E como o cache é consultado antes de `hr.get_employee` (linha 76), uma pergunta pessoal repetida nunca volta ao `hr-fake`. Por isso a mudança feita pelo RH no saldo não aparece, que é o segundo cenário do relato.

## Correção

[ADR 0001](../adr/0001-chave-e-politica-do-cache-de-respostas.md). A pergunta classificada como pessoal não lê nem grava nenhum dos dois caches: vai sempre à busca e ao modelo e, quando há `X-Employee-Id`, ao `hr-fake`, e sai com `origin: model` (`app/assistant/main.py`).

## Itens da suíte

- `inc02-saldo-de-cada-colaborador` (`evals/regression.jsonl`): a Ana recebe `disponível: 18 dias` e o Carlos `disponível: 7 dias`; depois do `PATCH` para 5 no `hr-fake`, o Carlos recebe `disponível: 5 dias`. As três respostas precisam ter `origin: model`.

Na baseline `evals/baselines/v1-baseline.json`, todos ficam `fail` na aplicação recebida.
