# Task 05. Telemetria: Collector, spans por etapa, captura por ambiente e redação

- Spec: [05-telemetria.md](../../specs/05-telemetria.md)
- Convenções e restrições: [00-visao-geral.md](../../specs/00-visao-geral.md)

## O que fazer

1. Adicionar `otel-collector` ao `compose.yaml` e a configuração em `otel/collector-config.yaml`, com a redação via OTTL.
2. Trocar o endpoint OTLP da aplicação para o Collector e `APP_ENV` para `${APP_ENV:-production}`.
3. Criar os spans por etapa e os atributos GenAI; remover `app.prompt` e `app.employee_id`.
4. Implementar a captura de conteúdo por ambiente numa decisão só em `telemetry.py`.
5. Verificar no Jaeger nos dois ambientes; entrada no `app/CHANGELOG.md`.

## Pronto quando

- [ ] `docker compose config` mostra `otel-collector` e a aplicação exporta para ele.
- [ ] Spans e atributos exigidos presentes no trace de uma pergunta respondida pelo modelo.
- [ ] Busca por CPF e salários no Jaeger dá `0` nos dois ambientes; em `production` o texto da pergunta dá `0`.
- [ ] Itens `INC-06` passam; golden continua passando.

Os critérios de aceite completos estão na spec. A task só vai para `done/` depois de aprovada pelo painel de QA.
