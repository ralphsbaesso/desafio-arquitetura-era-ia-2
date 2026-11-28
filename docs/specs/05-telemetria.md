# 05. Telemetria: Collector, spans por etapa e redação

Origem: requisito 3 do [desafio](../challenge.md) e INC-06.

## Objetivo

Enxergar cada etapa do `/ask` no Jaeger, decidir a captura de conteúdo por ambiente numa configuração só e garantir que CPF e salário nunca cheguem ao backend.

## Collector

- Serviço `otel-collector` no `compose.yaml`, imagem `otel/opentelemetry-collector-contrib` com versão fixa, configuração em `otel/collector-config.yaml` montada como somente leitura.
- Pipeline de traces: receptor OTLP (HTTP 4318), processador de redação, `batch`, exportador OTLP para o Jaeger.
- O `compose.yaml` define `OTEL_EXPORTER_OTLP_ENDPOINT: http://otel-collector:4318` no serviço `app`. É esse valor, e não o padrão do código, que vale: no passo 8 do roteiro o `app/` da tag roda com o compose da `main` e também exporta pelo Collector.
- O valor padrão em `config.py` também aponta para o Collector.
- Só o Collector fala com o Jaeger. `app` depende de `otel-collector` e `otel-collector` depende de `jaeger`, ambos com `condition: service_started`.
- O `otel-collector` **não tem healthcheck**: a imagem não traz shell, e um healthcheck por comando deixaria o `--wait` falhando para sempre.

## Redação no Collector

Última barreira, vale para qualquer ambiente e para qualquer atributo, inclusive os que alguém capturar por engano no futuro.

- Em todos os atributos de span, de evento de span e de resource com valor de texto, e na mensagem de status do span:
  - CPF (`\d{3}\.\d{3}\.\d{3}-\d{2}`) vira `[CPF]`;
  - o valor que segue o rótulo de salário (`Salário: R$ 4.850,00`) vira `Salário: [SALARIO]`. O padrão aceita o rótulo com ou sem acento.
- O processador roda com `error_mode: propagate`: se uma regra falhar, o lote é descartado, não exportado sem redação.
- Limite conhecido, registrado como risco residual no threat model: a redação é por padrão. CPF sem pontuação e salário citado sem o rótulo não são reconhecidos. Hoje esses dados só entram no prompt pelo bloco rotulado do colaborador, e o modelo responde com frases do contexto.
- Valores de benefício (`R$ 35,00`) não são redigidos: o suporte precisa deles.
- Lembretes de sintaxe: referência a grupo de captura é `$${1}`; a instrução OTTL inteira vai entre aspas simples no YAML, com strings em aspas duplas e cada `\` dobrado.

## Spans

O nome do serviço continua `vereda-assistant`. Uma requisição ao `/ask` gera um trace:

| Span | Quando | Atributos |
|---|---|---|
| `ask` (raiz) | sempre | `app.tenant_id`, `app.origin` |
| `cache.exact` | quando o cache é consultado | `app.cache.hit` |
| `embedding` | quando a pergunta é vetorizada | `gen_ai.operation.name=embeddings`, `gen_ai.request.model`, `gen_ai.usage.input_tokens` |
| `cache.semantic` | quando o cache é consultado | `app.cache.hit`, `app.cache.similarity` no acerto |
| `hr.lookup` | pergunta pessoal com colaborador identificado (`X-Employee-Id`); sem o header, a pergunta vai ao modelo sem o span e sem os dados | sem dados do colaborador |
| `retrieval.search` | quando chega à busca | `app.retrieval.doc_ids` |
| `chat gpt-fake-large` | chamada ao modelo | `gen_ai.operation.name=chat`, `gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.cache_read.input_tokens` |

- Os spans de `embedding` e de chat são criados em `llm.py`, o único componente que fala com o provider.
- `gen_ai.usage.cache_read.input_tokens` vem de `usage.prompt_tokens_details.cached_tokens`.
- Erro em uma etapa marca o span com status de erro e registra a exceção.
- O identificador do colaborador não vai para o trace.

## Captura de conteúdo por ambiente

Uma única decisão, em `telemetry.py`, derivada de `APP_ENV`:

| `APP_ENV` | Conteúdo no trace |
|---|---|
| `production` (padrão) | nenhum: nem pergunta, nem mensagens, nem resposta |
| `development` | mensagens enviadas ao modelo (system e user) em `gen_ai.input.messages` no span do chat; pergunta e resposta no span raiz (`app.question`, `app.answer`) |

- Qualquer outro valor de `APP_ENV` é tratado como `production`.
- O conteúdo é serializado preservando acentos (sem escape ASCII).
- Os atributos antigos `app.prompt` e `app.employee_id` deixam de existir.
- No compose, `APP_ENV` passa a ser `${APP_ENV:-production}`, para que o ambiente seja escolhido na subida:
  - produção: `docker compose up -d --build --wait`
  - desenvolvimento: `APP_ENV=development docker compose up -d --build --wait`

## Critérios de aceite

- `docker compose config` mostra `otel-collector`; o endpoint OTLP da aplicação aponta para ele.
- Em `production`, o trace de uma pergunta respondida pelo modelo tem os spans `ask`, `cache.exact`, `embedding`, `cache.semantic`, `retrieval.search` e o span do chat com os quatro atributos `gen_ai.*` exigidos; o span raiz tem `app.tenant_id` e `app.origin`.
- Em `production`, a busca no Jaeger pelo texto de uma pergunta feita não encontra nada.
- Em `development`, o trace mostra as mensagens enviadas ao modelo, com a data e a hora atuais.
- Nos dois ambientes, depois de perguntas pessoais dos quatro colaboradores, a busca por CPF e pelos quatro salários em `localhost:16686/api/traces?service=vereda-assistant&limit=500` dá `0`.
- Os itens `INC-06` da suíte passam; os do golden continuam passando.
- `app/CHANGELOG.md` ganha a entrada da mudança.
