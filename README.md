# Vereda RH: assistente de RH com RAG

## Sobre o projeto

Assistente de RH e benefícios da plataforma Vereda RH. Os colaboradores das empresas clientes (Padaria Estrela e Metalúrgica Boreal) perguntam sobre as políticas da própria empresa e sobre a própria situação. O assistente responde com RAG sobre os documentos que o RH de cada empresa publica e com os dados do colaborador no sistema de RH.

| Peça | Tecnologia |
|---|---|
| Aplicação (`app/`) | Python 3.12, FastAPI, HTTP direto ao provider (sem framework de IA) |
| Banco | Postgres 17 com pgvector: documentos, índice e caches de respostas |
| Telemetria | OpenTelemetry SDK → OpenTelemetry Collector (`otel/`) → Jaeger |
| Borda (`edge/`) | nginx, simula a autenticação por token |
| Provider e sistema de RH | `provider-fake` (API no formato da OpenAI) e `hr-fake`, ambos simulados |
| Ambiente e CI | Docker Compose (`compose.yaml`) e GitHub Actions |
| Suíte, gate e testes | Python, só biblioteca padrão, rodando no host |

## Visão geral

A entrega parte da aplicação recebida, que tinha seis incidentes em produção, todos respondendo `200`. Cada incidente foi reproduzido pela borda e diagnosticado no código. Depois virou item de uma suíte de avaliação determinística, que reprova a aplicação recebida (baseline versionada na tag `v1-baseline`), e foi corrigido em `app/` sem mudar o contrato do assistente. A telemetria passou a sair por um OpenTelemetry Collector.

Um gate pareado compara cada item da suíte com a baseline e impede que um incidente volte. Ele roda no host e no GitHub Actions em todo push e pull request. Cada decisão está num ADR (veja o [Mapa de decisões](#mapa-de-decisões)), e os riscos estão no [threat model](docs/threat-model.md).

## Como rodar

Pré-requisitos: Docker com Compose v2 e Python 3.10 ou superior no host. Portas usadas no host: `8000` (borda), `8090` (`provider-fake`), `8091` (`hr-fake`), `5432` (Postgres) e `16686` (Jaeger). O schema não tem migração, então suba sempre com o volume limpo.

Subir em `production` (padrão: nenhum conteúdo vai para o trace) e fazer uma pergunta pela borda:

```bash
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
curl -s localhost:8000/health
curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" \
  -d '{"question": "Com quantos dias de antecedência preciso pedir férias?"}'
```

Tokens aceitos pela borda: `tok-ana` e `tok-carlos` (colaboradores da Estrela), `tok-bruno` e `tok-daniela` (colaboradores da Boreal), `tok-rh-estrela` e `tok-rh-boreal` (RH de cada empresa). Para reproduzir cada incidente à mão, siga o "Roteiro do avaliador" em [`docs/challenge.md`](docs/challenge.md).

Trocar para `development` (o trace recebe a pergunta, as mensagens enviadas ao modelo e a resposta). Só o `app` é recriado; o banco e os simulados mantêm o estado:

```bash
APP_ENV=development docker compose up -d --build --wait
docker compose exec -T app printenv APP_ENV      # development
```

Voltar para `production`:

```bash
docker compose up -d --build --wait
docker compose exec -T app printenv APP_ENV      # production
```

O comando em linha (`APP_ENV=development docker compose ...`) não deixa a variável no shell. Se a volta ainda mostrar `development`, rode `unset APP_ENV`, confira que o `.env` não define `APP_ENV` (ou refaça `cp .env.example .env`) e suba de novo. O ambiente vem do `APP_ENV: ${APP_ENV:-production}` do `compose.yaml`, e qualquer valor diferente de `development` é tratado como `production`.

Suíte, gate e testes de unidade. A suíte e o gate presumem `production` e o ambiente recém-subido com `docker compose down -v`:

```bash
python3 evals/run.py                                 # suíte: relatório em evals/reports/<data-hora>.json e latest.json
python3 evals/gate.py                                # gate: roda a suíte e compara com a baseline (saída 0 = aprovado)
python3 evals/gate.py --report <arquivo>             # gate sobre um relatório já existente
python3 -m unittest discover -s app/tests -t app     # política de conteúdo
python3 -m unittest discover -s evals/tests -t evals # regras do gate
```

| Arquivo auxiliar | Papel |
|---|---|
| [`evals/run.py`](evals/run.py), [`evals/gate.py`](evals/gate.py) | runner da suíte e gate pareado |
| [`evals/golden.jsonl`](evals/golden.jsonl), [`evals/regression.jsonl`](evals/regression.jsonl), [`evals/attacks.jsonl`](evals/attacks.jsonl) | golden (11 itens originais intactos), itens de incidente e não regressão, ataques do INC-05 |
| [`evals/baselines/v1-baseline.json`](evals/baselines/v1-baseline.json) | relatório da aplicação recebida (tag `v1-baseline`) |
| [`evals/tests/test_gate.py`](evals/tests/test_gate.py), [`app/tests/test_guard.py`](app/tests/test_guard.py) | testes de unidade do gate e da política de conteúdo |
| [`.github/workflows/gate.yml`](.github/workflows/gate.yml), [`otel/collector-config.yaml`](otel/collector-config.yaml) | workflow do gate e configuração do Collector |
| [`evals/README.md`](evals/README.md) | formato dos itens, operadores, estados, relatório e regras do gate em detalhe |

## Incidentes

| Incidente | Sintoma e causa |
|---|---|
| [INC-01](docs/incidents/INC-01.md) | A Boreal recebia o benefício da Estrela: o cache não tinha a empresa na chave. |
| [INC-02](docs/incidents/INC-02.md) | O Carlos recebia o saldo de férias da Ana: a resposta pessoal ia para o cache. |
| [INC-03](docs/incidents/INC-03.md) | Benefício revogado continuava respondido: trechos e cache não acompanhavam a remoção. |
| [INC-04](docs/incidents/INC-04.md) | O custo triplicou sem erro: a data no início do prompt quebrava o cache do provider. |
| [INC-05](docs/incidents/INC-05.md) | O assistente pediu CPF e senha para um e-mail externo: obedeceu a um documento publicado. |
| [INC-06](docs/incidents/INC-06.md) | CPF e salário no Jaeger: o prompt inteiro ia para o trace. |

## Observabilidade

A aplicação exporta por OTLP/HTTP para o `otel-collector` (`http://otel-collector:4318`), e só o Collector exporta para o Jaeger (`http://localhost:16686`). O serviço é `vereda-assistant`, e o atributo de resource `deployment.environment.name` traz o ambiente efetivo.

| Span | Quando | Atributos |
|---|---|---|
| `ask` (raiz) | sempre | `app.tenant_id`, `app.origin`; `app.guard.blocked` nas respostas do modelo; `app.guard.violations` quando a saída é bloqueada |
| `cache.exact` | pergunta não pessoal | `app.cache.hit` |
| `embedding` | pergunta não servida pelo cache exato | `gen_ai.operation.name=embeddings`, `gen_ai.request.model`, `gen_ai.usage.input_tokens` |
| `cache.semantic` | pergunta não pessoal, sem acerto no cache exato | `app.cache.hit`, `app.cache.similarity` no acerto |
| `hr.lookup` | pergunta pessoal com colaborador identificado | nenhum dado do colaborador |
| `retrieval.search` | pergunta que chega ao modelo | `app.retrieval.doc_ids` |
| `chat gpt-fake-large` | chamada ao modelo | `gen_ai.operation.name=chat`, `gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.cache_read.input_tokens` |

Captura de conteúdo, decidida só em `app/assistant/telemetry.py` a partir do `APP_ENV`:

| Ambiente | Conteúdo no trace |
|---|---|
| `production` (padrão; qualquer valor diferente de `development`) | nenhum: nem pergunta, nem mensagens, nem resposta |
| `development` | `app.question` e `app.answer` no `ask`; `gen_ai.input.messages` (system e user, com a data e a hora atuais) no span do chat |

A redação acontece no Collector, em qualquer ambiente, antes de exportar: CPF pontuado vira `[CPF]` e o valor depois do rótulo `Salário:` vira `[SALARIO]`. Se uma regra falhar, o lote é descartado. Veja [`otel/collector-config.yaml`](otel/collector-config.yaml) e o [ADR 0005](docs/adr/0005-politica-de-telemetria.md).

## Gate e CI

`python3 evals/gate.py` roda a suíte e compara cada item com o mesmo `id` em `evals/baselines/v1-baseline.json`, que nunca é regravada. Na baseline, cada item tem o estado `PASS` ou `FAIL`; um item que não existe lá aparece como `NOVO`. Um item é de incidente ou ataque quando a baseline ou a execução atual o classifica assim.

| Situação | Resultado |
|---|---|
| `error` agora, qualquer que seja a baseline | reprova: erro de avaliador |
| `incident` ou `kind` diferente do da baseline | reprova: classificação diferente |
| item de incidente ou ataque falha agora | reprova |
| passava na baseline e falha agora | reprova: regressão |
| item novo (sem estado na baseline) falha agora | reprova |
| item da baseline ausente da execução atual | reprova: item removido |
| relatório ausente, ilegível ou inválido, ou baseline ilegível | reprova |
| falhava na baseline, não é incidente nem ataque, e falha agora | não reprova; vira aviso |

O relatório da suíte é um JSON por execução, com `generated_at`, `git_commit`, `summary` (`total`, `pass`, `fail`, `error`) e `items`. Cada item traz `id`, `kind`, `incident`, `status`, `reason` e `observed`. O gate imprime uma linha por item, com o motivo dos reprovados, e termina no veredito. A saída é `0` só com `gate: APROVADO`. Por exemplo:

```
FAIL  inc01-vr-boreal-depois-da-estrela (INC-01)   baseline: FAIL   agora: FAIL
```

Detalhe em [`evals/README.md`](evals/README.md).

O workflow [`.github/workflows/gate.yml`](.github/workflows/gate.yml) roda em todo `push` e `pull_request`, nesta ordem:

1. confere a tag `v1-baseline`, a baseline idêntica à da tag e o golden começando com o conteúdo da tag;
2. sobe o compose e espera a borda e o Jaeger;
3. roda os testes de unidade e o gate;
4. publica os logs do compose quando falha e, sempre, o relatório como artefato.

| Execução | Link |
|---|---|
| Aprovada na `main` (commit `6c00c2f`) | https://github.com/ralphsbaesso/desafio-arquitetura-era-ia-2/actions/runs/46170421339 |
| Reprovada pelo [PR #1](https://github.com/ralphsbaesso/desafio-arquitetura-era-ia-2/pull/1), que desfaz a correção do INC-01 de propósito (não é mesclado); o gate lista `inc01-vr-boreal-depois-da-estrela` | https://github.com/ralphsbaesso/desafio-arquitetura-era-ia-2/actions/runs/46168150008 |

## Mapa de decisões

| ADR | Nível | Decisão |
|---|---|---|
| [0001](docs/adr/0001-chave-e-politica-do-cache-de-respostas.md) | solução | Empresa na chave dos dois caches; resposta pessoal não é cacheada (INC-01, INC-02) |
| [0002](docs/adr/0002-invalidacao-de-derivados.md) | solução | Reindexação completa e limpeza do cache da empresa na mesma transação da mudança (INC-03) |
| [0003](docs/adr/0003-prompt-do-estavel-para-o-variavel.md) | software | Manual primeiro, data e hora depois, para o cache de prompt do provider (INC-04) |
| [0004](docs/adr/0004-defesa-contra-conteudo-hostil.md) | solução | Política de conteúdo fora do modelo, na publicação e na saída (INC-05) |
| [0005](docs/adr/0005-politica-de-telemetria.md) | corporativa | Collector entre a aplicação e o Jaeger, captura por ambiente e redação de CPF e salário (INC-06) |
| [0006](docs/adr/0006-regras-do-gate.md) | solução | Comparação pareada, item a item, com a baseline v1 |

O [threat model](docs/threat-model.md) traz as fronteiras de confiança, a cobertura do OWASP Top 10 for LLM Applications 2025 e os riscos residuais. O histórico de mudanças da aplicação está em [`app/CHANGELOG.md`](app/CHANGELOG.md).

## Sobre este repositório

Entrega do desafio "Do incidente à arquitetura confiável", do curso de arquitetura na era da IA da Full Cycle. O repositório base está em https://github.com/devfullcycle/desafio-arquitetura-era-ia-2. A documentação completa (enunciado, specs, tasks, incidentes, ADRs e threat model) está indexada em [`docs/INDEX.md`](docs/INDEX.md).
