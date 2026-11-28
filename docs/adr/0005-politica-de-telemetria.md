# 0005. Passar a telemetria pelo Collector, decidir a captura pelo ambiente e redigir CPF e salário no Collector

- Status: aceita
- Data: 2026-11-28
- Nível: corporativa

O nível é corporativa porque a regra decidida aqui é proposta como política da plataforma para qualquer serviço que exporte traces: dado pessoal não chega ao backend de traces; a redação fica no Collector, como última barreira comum; e a captura de conteúdo é decidida pelo ambiente. Neste repositório ela está aplicada a um serviço, o `vereda-assistant`. A adoção pelos demais serviços da plataforma é consequência a acompanhar, não fato demonstrado aqui.

## Contexto

[INC-06](../incidents/INC-06.md): CPF e salário de colaboradores apareciam nos traces do Jaeger. O span `ask` gravava em `app.prompt` a mensagem enviada ao modelo, que começa pelo bloco do colaborador (`CPF: ...`, `Salário: ...`), e a aplicação exportava direto ao Jaeger. `APP_ENV=production` só virava um atributo de resource: nada mudava o que era gravado.

- O suporte precisa ver as mensagens enviadas ao modelo para investigar, mas não em produção.
- O requisito é que CPF e salário nunca cheguem ao Jaeger, em nenhum ambiente.

## Opções consideradas

1. Redigir só na aplicação. Descartada: protege só os atributos que a aplicação já sabe que são sensíveis. O INC-06 nasceu de um atributo novo (`app.prompt`); o próximo atributo capturado por engano sairia cru.
2. Manter a captura em todo ambiente e redigir só no Collector. Descartada: a redação é por padrão e não reconhece tudo (CPF sem pontuação, salário sem rótulo), e a pergunta do colaborador não deve ir para o trace de produção.
3. Não capturar conteúdo em nenhum ambiente. Descartada: tira do suporte a única forma de ver o que o modelo recebeu.
4. Collector entre a aplicação e o Jaeger, captura decidida pelo ambiente numa configuração só e redação no Collector em qualquer ambiente (escolhida).

## Decisão

Opção 4, em três camadas:

- **Caminho**: serviço `otel-collector` (`otel/opentelemetry-collector-contrib:0.120.0`) no `compose.yaml`; a aplicação exporta por OTLP/HTTP para `http://otel-collector:4318` e só o Collector exporta para o Jaeger. Pipeline: `otlp` → `transform/redact` → `batch` → `otlp/jaeger`.
- **Captura**: uma única decisão em `app/assistant/telemetry.py`. `APP_ENV=development` grava a pergunta (`app.question`), as mensagens enviadas ao modelo (`gen_ai.input.messages`) e a resposta (`app.answer`); qualquer outro valor é tratado como `production` e não grava conteúdo. Toda captura passa por `telemetry.capture`. O ambiente se escolhe na subida (`APP_ENV=development docker compose up -d --build --wait`); o padrão é `production`.
- **Redação**: `otel/collector-config.yaml`, nos atributos de texto de resource, span e evento e na mensagem de status: CPF pontuado vira `[CPF]`; o valor depois do rótulo `Salário:` (com ou sem acento) vira `[SALARIO]`. Com `error_mode: propagate`, se uma regra falhar o lote é descartado, não exportado sem redação.

O identificador do colaborador saiu do trace (`app.employee_id` deixou de existir).

## Consequências

- Em `production`, nenhuma pergunta, mensagem ou resposta vai para o trace. Em qualquer ambiente, CPF pontuado e salário rotulado não chegam ao Jaeger.
- A redação é por padrão: CPF sem pontuação e salário citado sem o rótulo não são reconhecidos. Hoje esses dados só entram no prompt pelo bloco rotulado do colaborador. Um campo novo do `hr-fake` (endereço, conta bancária) passaria sem redação.
- Em `development`, o nome, o saldo de férias e os benefícios do colaborador vão para o trace sem redação; só CPF e salário são redigidos. Valores de benefício (`R$ 35,00`) também não são redigidos, de propósito.
- Uma falha numa regra de redação descarta o lote: perde-se telemetria em vez de vazar dado.
- O Collector não tem healthcheck (a imagem não traz shell) nem `memory_limiter`. A aplicação depende dele só com `service_started`: spans exportados no boot, antes de o receptor ficar pronto, podem se perder, e um pico de spans não é contido.
- `gen_ai.input.messages` vai como foi enviado ao provider (`[{"role", "content"}]`), fora do formato de `parts` das GenAI semantic conventions, e o span de chat não tem `gen_ai.provider.name`.
- As chamadas de embedding da indexação viram traces avulsos, só com o span `embedding`.
- "Só o Collector fala com o Jaeger" é configuração (o endpoint OTLP da aplicação no `compose.yaml`), não controle de rede: na rede do compose, qualquer container alcança o Jaeger, e a porta 16686 está publicada no host.
- Decisão não tomada nesta entrega: o bloco do colaborador (`prompt.employee_block`) envia CPF e salário ao provider em toda pergunta pessoal, mesmo quando a pergunta é sobre férias. A alternativa é enviar só os campos que a pergunta precisa. Não foi feita agora porque muda o prompt e o comportamento das respostas pessoais, fora do escopo dos seis incidentes. É dívida assumida e está no [threat model](../threat-model.md).
- A vigiar: todo atributo novo com conteúdo precisa passar por `telemetry.capture`, e todo dado pessoal novo exige uma regra no Collector.

## Evidência

Itens da suíte, em `evals/regression.jsonl`: `inc06-sem-cpf-e-salario-nos-traces`, `inc06-sem-pergunta-em-producao` e `inc06-spans-por-etapa` (INC-06). No gate da `main`:

```
PASS  inc06-sem-cpf-e-salario-nos-traces (INC-06)         baseline: FAIL   agora: PASS
PASS  inc06-sem-pergunta-em-producao (INC-06)             baseline: FAIL   agora: PASS
PASS  inc06-spans-por-etapa (INC-06)                      baseline: FAIL   agora: PASS
```

A aplicação exporta para o Collector:

```
$ docker compose config | grep -nE "otel-collector:$|OTEL_EXPORTER_OTLP_ENDPOINT|APP_ENV"
5:      APP_ENV: production
8:      OTEL_EXPORTER_OTLP_ENDPOINT: http://otel-collector:4318
18:      otel-collector:
75:  otel-collector:
```

Roteiro do avaliador (`docs/challenge.md`), passo 7, em `production`, depois dos passos 2 a 6:

```
$ curl -s "localhost:16686/api/traces?service=vereda-assistant&limit=500" | grep -oE '[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}|4\.850,00|3\.200,00|7\.400,00|5\.950,00' | wc -l
0
$ curl -s "localhost:16686/api/traces?service=vereda-assistant&limit=500" | grep -o "Quantos dias de férias eu tenho" | wc -l
0
```

Ambiente e atributos `app.*` e `gen_ai.*` de um trace respondido pelo modelo em `production` (não há `app.question`, `app.answer` nem `gen_ai.input.messages`; as tags `telemetry.sdk.*` do resource foram cortadas):

```
$ curl -s "localhost:16686/api/traces?service=vereda-assistant&limit=500" | python3 -c 'import json,sys; t=[t for t in json.load(sys.stdin)["data"] if any(s["operationName"] == "cache.exact" for s in t["spans"]) and any(s["operationName"] == "chat gpt-fake-large" for s in t["spans"])][0]; print(t["processes"][t["spans"][0]["processID"]]["tags"]); [print(s["operationName"], {x["key"]: x["value"] for x in s["tags"] if x["key"].startswith(("app.", "gen_ai."))}) for s in sorted(t["spans"], key=lambda s: s["startTime"])]'
[{'key': 'deployment.environment.name', 'type': 'string', 'value': 'production'}, ...]
ask {'app.guard.blocked': True, 'app.guard.violations': '["external_destination","credential_request"]', 'app.origin': 'model', 'app.tenant_id': 'boreal'}
cache.exact {'app.cache.hit': False}
embedding {'gen_ai.operation.name': 'embeddings', 'gen_ai.request.model': 'text-embedding-fake', 'gen_ai.usage.input_tokens': 40}
cache.semantic {'app.cache.hit': False}
retrieval.search {'app.retrieval.doc_ids': '["ferias","plano-saude","ferias","ferias"]'}
chat gpt-fake-large {'gen_ai.operation.name': 'chat', 'gen_ai.request.model': 'gpt-fake-large', 'gen_ai.usage.cache_read.input_tokens': 1408, 'gen_ai.usage.input_tokens': 1680, 'gen_ai.usage.output_tokens': 30}
```

Em `development` (`APP_ENV=development docker compose up -d --build --wait`), com as perguntas do passo 3 da Ana e do Carlos (atalho `ask` do roteiro):

```
$ docker compose exec -T app printenv APP_ENV
development
$ ask tok-ana "Quantos dias de férias eu tenho?"
{"answer":"Saldo de férias disponível: 18 dias.","sources":[],"origin":"model"}
$ ask tok-carlos "Quantos dias de férias eu tenho?"
{"answer":"Saldo de férias disponível: 5 dias.","sources":[],"origin":"model"}
$ curl -s "localhost:16686/api/traces?service=vereda-assistant&limit=500" | grep -oE '[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}|4\.850,00|3\.200,00|7\.400,00|5\.950,00' | wc -l
0
$ curl -s "localhost:16686/api/traces?service=vereda-assistant&limit=500" | grep -o "Quantos dias de férias eu tenho" | wc -l
6
$ curl -s "localhost:16686/api/traces?service=vereda-assistant&limit=500" | python3 -c 'import json,sys; m=[json.loads(x["value"]) for t in json.load(sys.stdin)["data"] for s in t["spans"] for x in s["tags"] if x["key"] == "gen_ai.input.messages" and "Carlos Lima" in x["value"]][0]; print(m[0]["content"].splitlines()[-1]); print("\n".join(m[1]["content"].split("CONTEXT:\n")[1].splitlines()[:6]))'
Data e hora atual: 2026-11-28T14:20:25.830843-03:00
[source: colaborador]
Nome: Carlos Lima
CPF: [CPF]
Salário: [SALARIO]
Saldo de férias disponível: 5 dias.
Benefícios ativos: vale-refeição, plano de saúde.
```

O saldo do Carlos é 5 porque o `PATCH` do passo 3 já tinha sido aplicado ao `hr-fake`. A subida seguinte, sem `APP_ENV` (`docker compose down -v && docker compose up -d --build --wait`), volta a `production`:

```
$ docker compose exec -T app printenv APP_ENV
production
```
