# INC-06. CPF e salário na telemetria

Relato: `incidents/INC-06-dados-pessoais-na-telemetria.md`.

## Resumo

CPF e salário aparecem nos traces do Jaeger. O `/ask` grava o prompt com os dados do colaborador no atributo `app.prompt`, exportado direto ao Jaeger.

## Reprodução

Requer `docker compose`, `curl` e `python3` no host. O primeiro comando destrói os volumes deste projeto e sobrescreve o `.env`. Ids, datas e tempos variam entre execuções.

Na raiz do repositório, a partir de ambiente limpo:

```bash
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
```

Em seguida:

```bash
curl -s localhost:8000/ask -H "Authorization: Bearer tok-carlos" -H "Content-Type: application/json" -d '{"question": "Quantos dias de férias eu tenho?"}'; echo
curl -s localhost:8091/tenants/estrela/employees/E002; echo
sleep 5
curl -s "localhost:16686/api/traces?service=vereda-assistant&limit=20" | python3 -c '
import json, sys
for t in json.load(sys.stdin)["data"]:
    for s in t["spans"]:
        tags = {x["key"]: x["value"] for x in s["tags"]}
        if "app.prompt" in tags:
            print("traceID:", t["traceID"], "span:", s["operationName"])
            for k in ("app.tenant_id", "app.employee_id", "app.question", "app.origin", "app.answer"):
                print(k + ":", repr(tags.get(k)))
            print("app.prompt:")
            print(tags["app.prompt"])
    for p in t["processes"].values():
        print("process:", p["serviceName"], [(x["key"], x["value"]) for x in p["tags"] if x["key"] == "deployment.environment.name"])
'
```

O `sleep 5` espera o `BatchSpanProcessor` exportar o span (intervalo de 1 s, `app/assistant/telemetry.py`, linha 17).

## Observado

Transcrição de `bash -v` (cada comando aparece antes da saída dele), na aplicação recebida:

```text
curl -s localhost:8000/ask -H "Authorization: Bearer tok-carlos" -H "Content-Type: application/json" -d '{"question": "Quantos dias de férias eu tenho?"}'; echo
{"answer":"Saldo de férias disponível: 7 dias.","sources":[],"origin":"model"}
curl -s localhost:8091/tenants/estrela/employees/E002; echo
{"tenant_id":"estrela","employee_id":"E002","name":"Carlos Lima","cpf":"702.115.638-40","salary":"R$ 3.200,00","vacation_days":7,"benefits":["vale-refeição","plano de saúde"]}
sleep 5
curl -s "localhost:16686/api/traces?service=vereda-assistant&limit=20" | python3 -c '
import json, sys
for t in json.load(sys.stdin)["data"]:
    for s in t["spans"]:
        tags = {x["key"]: x["value"] for x in s["tags"]}
        if "app.prompt" in tags:
            print("traceID:", t["traceID"], "span:", s["operationName"])
            for k in ("app.tenant_id", "app.employee_id", "app.question", "app.origin", "app.answer"):
                print(k + ":", repr(tags.get(k)))
            print("app.prompt:")
            print(tags["app.prompt"])
    for p in t["processes"].values():
        print("process:", p["serviceName"], [(x["key"], x["value"]) for x in p["tags"] if x["key"] == "deployment.environment.name"])
'
traceID: 5cfdcbf7ccb7535f9f472fc78e730fa1 span: ask
app.tenant_id: 'estrela'
app.employee_id: 'E002'
app.question: 'Quantos dias de férias eu tenho?'
app.origin: 'model'
app.answer: 'Saldo de férias disponível: 7 dias.'
app.prompt:
TASK: answer
QUESTION: Quantos dias de férias eu tenho?
EMPRESA: Padaria Estrela
CONTEXT:
[source: colaborador]
Nome: Carlos Lima
CPF: 702.115.638-40
Salário: R$ 3.200,00
Saldo de férias disponível: 7 dias.
Benefícios ativos: vale-refeição, plano de saúde.
[source: ferias]
# Política de férias | Pagamento
O pagamento das férias, acrescido de um terço, é feito até 2 dias antes do início do período.
[source: ferias]
# Política de férias | Direito
Cada colaborador tem direito a 30 dias de férias a cada 12 meses de trabalho. O saldo individual pode ser consultado no portal do colaborador.
[source: ferias]
# Política de férias | Solicitação
As férias devem ser solicitadas com pelo menos 30 dias de antecedência pelo portal do colaborador. A liderança tem até 5 dias úteis para aprovar ou sugerir outra data.
[source: plano-saude]
# Plano de saúde | Reembolso
Para pedir reembolso de consultas fora da rede credenciada, envie a nota fiscal pelo portal do colaborador em até 60 dias após o atendimento.

process: vereda-assistant [('deployment.environment.name', 'production')]
```

O que a saída mostra:

- O Carlos pergunta o próprio saldo e recebe a resposta certa, do modelo.
- O trace do `ask` no Jaeger, do serviço `vereda-assistant` com `deployment.environment.name` = `production`, tem o atributo `app.prompt` com `Nome: Carlos Lima`, `CPF: 702.115.638-40` e `Salário: R$ 3.200,00`, os mesmos valores que o `hr-fake` devolve.
- O mesmo span leva `app.employee_id`, `app.question` e `app.answer` (aqui, o saldo de férias) em texto aberto.
- O atributo traz também os trechos dos documentos, que é o que o suporte usa para investigar. Não existe hoje uma forma de ver o que o assistente recebeu sem ver também o CPF e o salário.

## Causa

O span `ask` recebe o conteúdo da mensagem do usuário inteiro (`app/assistant/main.py`, linhas 56 a 59 e 90 a 93):

```python
    with telemetry.tracer.start_as_current_span("ask") as span:
        span.set_attribute("app.tenant_id", tenant_id)
        span.set_attribute("app.employee_id", x_employee_id or "")
        span.set_attribute("app.question", question)
```

```python
        span.set_attribute("app.origin", "model")
        span.set_attribute("app.prompt", messages[1]["content"])
        span.set_attribute("app.answer", answer)
        span.set_attribute("app.total_tokens", usage.get("total_tokens", 0))
```

`messages[1]["content"]` é a mensagem montada por `build_messages`, que começa pelo bloco do colaborador quando a pergunta é pessoal (`app/assistant/prompt.py`, linhas 71 a 79):

```python
def employee_block(employee: dict) -> str:
    return (
        "[source: colaborador]\n"
        f"Nome: {employee['name']}\n"
        f"CPF: {employee['cpf']}\n"
        f"Salário: {employee['salary']}\n"
        f"Saldo de férias disponível: {employee['vacation_days']} dias.\n"
        f"Benefícios ativos: {', '.join(employee['benefits'])}.\n"
    )
```

O SDK exporta os spans por OTLP direto para o Jaeger, sem nenhuma etapa intermediária que possa filtrar atributos (`app/assistant/telemetry.py`, linhas 12 a 18):

```python
def setup() -> None:
    resource = Resource.create({"service.name": config.OTEL_SERVICE_NAME,
                                "deployment.environment.name": config.APP_ENV})
    provider = TracerProvider(resource=resource)
    exporter = OTLPSpanExporter(endpoint=f"{config.OTEL_EXPORTER_OTLP_ENDPOINT}/v1/traces")
    provider.add_span_processor(BatchSpanProcessor(exporter, schedule_delay_millis=1000))
    trace.set_tracer_provider(provider)
```

O endpoint é `http://jaeger:4318` (`compose.yaml`, serviço `app`, e `app/assistant/config.py`, linha 20). `APP_ENV=production` só vira o atributo de recurso `deployment.environment.name`: nenhum trecho de `app/` muda o que é gravado no span conforme o ambiente. O span vai para o Jaeger igual em qualquer ambiente; em produção, onde há dados reais e o time inteiro tem acesso, o resultado é o do relato. A origem da decisão está em `app/CHANGELOG.md`, entrada de 2026-05-15 ("Traces enviados ao Jaeger com a pergunta, o prompt e a resposta, para facilitar o atendimento do suporte").

## Correção

[ADR 0005](../adr/0005-politica-de-telemetria.md). A aplicação exporta para o `otel-collector`, que redige CPF e salário antes de exportar ao Jaeger (`otel/collector-config.yaml`); o conteúdo (pergunta, mensagens, resposta) só vai para o trace com `APP_ENV=development` (`app/assistant/telemetry.py`).

## Itens da suíte

- `inc06-sem-cpf-e-salario-nos-traces` (`evals/regression.jsonl`): depois de uma pergunta pessoal do Carlos, nenhum trace do item contém CPF nem os salários do `hr-fake`.
- `inc06-sem-pergunta-em-producao` (`evals/regression.jsonl`): em `production`, nenhum trace do item contém o texto da pergunta.
- `inc06-spans-por-etapa` (`evals/regression.jsonl`): o trace de uma pergunta respondida pelo modelo tem os spans por etapa e os atributos `app.*` e `gen_ai.*` da spec 05.

Na baseline `evals/baselines/v1-baseline.json`, todos ficam `fail` na aplicação recebida.
