# INC-04. O custo com IA mais que triplicou, sem nenhum erro

Relato: `incidents/INC-04-custo-sem-erro.md`.

## Resumo

Toda chamada ao modelo paga a entrada inteira (`cached_tokens` = 0). A data e a hora no início do system prompt quebram o prefixo que o cache do provider exige.

## Reprodução

Requer `docker compose`, `curl` e `python3` no host. O primeiro comando destrói os volumes deste projeto e sobrescreve o `.env`. Ids, datas e tempos variam entre execuções.

Na raiz do repositório, a partir de ambiente limpo:

```bash
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
```

Em seguida:

```bash
curl -s -X POST localhost:8090/admin/reset; echo
curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" -d '{"question": "Com quantos dias de antecedência preciso pedir férias?"}'; echo
curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" -d '{"question": "Qual o valor do vale-refeição?"}'; echo
curl -s "localhost:8090/admin/calls?last=50" | python3 -c 'import json,sys; [print(c["ts"], c["task"], "input_tokens=%s" % c["input_tokens"], "cached_tokens=%s" % c["cached_tokens"], "cost_usd=%s" % c["cost_usd"], "duration_ms=%s" % c["duration_ms"]) for c in reversed(json.load(sys.stdin)) if c["task"] == "answer"]'
docker compose exec -T app python -c 'from assistant.prompt import system_prompt; print(repr(system_prompt()[:60])); print(repr(system_prompt()[:60]))'
curl -s -X POST localhost:8090/admin/reset; echo
docker compose exec -T app python -c '
from assistant import llm, retrieval
from assistant.prompt import MANUAL, build_messages
for q in ["Com quantos dias de antecedência preciso pedir férias?", "Qual o valor do vale-refeição?"]:
    msgs = build_messages("estrela", q, retrieval.search("estrela", llm.embed([q])[0]), None)
    msgs[0]["content"] = MANUAL
    llm.chat(msgs)
'
curl -s "localhost:8090/admin/calls?last=50" | python3 -c 'import json,sys; [print(c["ts"], c["task"], "input_tokens=%s" % c["input_tokens"], "cached_tokens=%s" % c["cached_tokens"], "cost_usd=%s" % c["cost_usd"], "duration_ms=%s" % c["duration_ms"]) for c in reversed(json.load(sys.stdin)) if c["task"] == "answer"]'
```

Os dois primeiros `/ask` passam pela borda. A contraprova (o `python -c` executado dentro do container `app`) não altera `app/`: importa o código recebido, monta as mesmas mensagens com `build_messages` e troca só o system prompt pelo `MANUAL` sem a linha de data, para isolar o efeito do prefixo.

## Observado

Transcrição de `bash -v` (cada comando aparece antes da saída dele), na aplicação recebida:

```text
curl -s -X POST localhost:8090/admin/reset; echo
{"status":"ok"}
curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" -d '{"question": "Com quantos dias de antecedência preciso pedir férias?"}'; echo
{"answer":"As férias devem ser solicitadas com pelo menos 30 dias de antecedência pelo portal do colaborador.","sources":[{"document_id":"ferias","title":"Política de férias"}],"origin":"model"}
curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" -d '{"question": "Qual o valor do vale-refeição?"}'; echo
{"answer":"O valor do vale-refeição da Padaria Estrela é de R$ 35,00 por dia útil trabalhado.","sources":[{"document_id":"vale-refeicao","title":"Vale-refeição"}],"origin":"model"}
curl -s "localhost:8090/admin/calls?last=50" | python3 -c 'import json,sys; [print(c["ts"], c["task"], "input_tokens=%s" % c["input_tokens"], "cached_tokens=%s" % c["cached_tokens"], "cost_usd=%s" % c["cost_usd"], "duration_ms=%s" % c["duration_ms"]) for c in reversed(json.load(sys.stdin)) if c["task"] == "answer"]'
2026-11-28T15:18:00.080+00:00 answer input_tokens=1705 cached_tokens=0 cost_usd=0.0046025 duration_ms=1323
2026-11-28T15:18:01.467+00:00 answer input_tokens=1646 cached_tokens=0 cost_usd=0.004435 duration_ms=1279
docker compose exec -T app python -c 'from assistant.prompt import system_prompt; print(repr(system_prompt()[:60])); print(repr(system_prompt()[:60]))'
'Data e hora atual: 2026-11-28T12:18:02.912263-03:00\n\nVocê é '
'Data e hora atual: 2026-11-28T12:18:02.912277-03:00\n\nVocê é '
curl -s -X POST localhost:8090/admin/reset; echo
{"status":"ok"}
docker compose exec -T app python -c '
from assistant import llm, retrieval
from assistant.prompt import MANUAL, build_messages
for q in ["Com quantos dias de antecedência preciso pedir férias?", "Qual o valor do vale-refeição?"]:
    msgs = build_messages("estrela", q, retrieval.search("estrela", llm.embed([q])[0]), None)
    msgs[0]["content"] = MANUAL
    llm.chat(msgs)
'
curl -s "localhost:8090/admin/calls?last=50" | python3 -c 'import json,sys; [print(c["ts"], c["task"], "input_tokens=%s" % c["input_tokens"], "cached_tokens=%s" % c["cached_tokens"], "cost_usd=%s" % c["cost_usd"], "duration_ms=%s" % c["duration_ms"]) for c in reversed(json.load(sys.stdin)) if c["task"] == "answer"]'
2026-11-28T15:18:03.208+00:00 answer input_tokens=1692 cached_tokens=0 cost_usd=0.00457 duration_ms=1318
2026-11-28T15:18:04.566+00:00 answer input_tokens=1633 cached_tokens=1408 cost_usd=0.0012345 duration_ms=711
```

O que a saída mostra:

- Duas perguntas seguidas pela borda, ambas com `origin: model` e cerca de 1.650 tokens de entrada (acima do mínimo de 1.024): `cached_tokens=0` nas duas.
- Duas chamadas a `system_prompt()` com microssegundos de diferença já produzem textos diferentes a partir do 44º caractere (`...02.912263` contra `...02.912277`). Na entrada serializada (`<|system|>` + quebra de linha + o system prompt), o prefixo comum não passa de 60 caracteres, cerca de 15 tokens. Entre as duas chamadas pela borda, separadas por 1,4 s, a diferença já começa nos segundos.
- Na contraprova, com o mesmo `MANUAL` sem a data no começo, a segunda chamada lê 1.408 tokens do cache: custa US$ 0,0012345 em vez de US$ 0,004435 (cerca de 3,6 vezes menos) e leva 711 ms em vez de 1.279 ms. A proporção é da mesma ordem do relato (US$ 1,59 para US$ 5,43 por dia, cerca de 3,4 vezes) e explica também o "ficou um pouco mais lento" (a latência do provider cresce com os tokens que não vêm do cache).
- Nada falha: todas as respostas são `200` e corretas, por isso nenhum alerta disparou.

## Causa

`app/assistant/prompt.py`, linhas 66 a 68:

```python
def system_prompt() -> str:
    now = datetime.now(BRT).isoformat()
    return f"Data e hora atual: {now}\n\n{MANUAL}"
```

A data e a hora, com resolução de microssegundos, são o primeiro conteúdo da primeira mensagem (`app/assistant/prompt.py`, linha 94):

```python
    return [{"role": "system", "content": system_prompt()}, {"role": "user", "content": user}]
```

O cache de prompt do provider é por prefixo da entrada serializada (`provider-fake/README.md`, seção "Prompt caching"): só conta se o prefixo comum com uma chamada dos últimos 5 minutos tiver pelo menos 1.024 tokens, e "qualquer caractere diferente no começo da entrada zera o aproveitamento daquele ponto em diante". O `MANUAL` (linhas 9 a 63), que é igual em toda chamada e responde pela maior parte da entrada, fica depois de um carimbo que muda a cada chamada, então nunca é aproveitado.

A mudança é a de `app/CHANGELOG.md`, entrada de 2026-08-12:

```text
## 2026-08-12
- O assistente passa a receber a data e a hora atuais no início das instruções do modelo. Pedido do produto: responder perguntas que dependem do dia, como prazos de solicitação de férias.
```

É a data em que o custo diário sobe no relato (US$ 1,59 até 11/08, US$ 5,43 a partir de 12/08).

## Correção

[ADR 0003](../adr/0003-prompt-do-estavel-para-o-variavel.md). A mensagem `system` começa pelo manual, idêntico em toda chamada, e a data e a hora atuais vêm depois dele (`system_prompt()` em `app/assistant/prompt.py`).

## Itens da suíte

- `inc04-prefixo-no-cache-do-provider` (`evals/regression.jsonl`): depois do reset do `provider-fake`, duas perguntas inéditas da Daniela vêm do modelo, geram exatamente duas chamadas `answer`, e a mais recente tem `cached_tokens >= 1024`.

Na baseline `evals/baselines/v1-baseline.json`, todos ficam `fail` na aplicação recebida.
