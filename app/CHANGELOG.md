# Changelog do assistente

## 2026-11-28
- Telemetria (INC-06): os traces passam pelo OpenTelemetry Collector (`otel-collector`), que redige CPF e salário antes de exportar ao Jaeger; a aplicação não exporta mais direto ao Jaeger.
- Um span por etapa do `/ask`: `ask`, `cache.exact`, `embedding`, `cache.semantic`, `hr.lookup`, `retrieval.search` e `chat <modelo>`, este com os atributos GenAI de modelo e de tokens (inclusive `gen_ai.usage.cache_read.input_tokens`).
- A captura de conteúdo é decidida pelo `APP_ENV`: em `production` (padrão) nenhuma pergunta, mensagem ou resposta vai para o trace; em `development` vão as mensagens enviadas ao modelo (`gen_ai.input.messages`), a pergunta e a resposta. Os atributos `app.prompt`, `app.employee_id`, `app.semantic_similarity` e `app.total_tokens` deixam de existir.

## 2026-08-12
- O assistente passa a receber a data e a hora atuais no início das instruções do modelo. Pedido do produto: responder perguntas que dependem do dia, como prazos de solicitação de férias.

## 2026-07-20
- Cache semântico de respostas no pgvector: perguntas parecidas reaproveitam uma resposta já gerada (similaridade mínima de 0,92). Objetivo: reduzir custo e tempo de resposta.

## 2026-07-01
- Cache exato de respostas: a mesma pergunta não chama o modelo de novo.

## 2026-06-10
- O RH de cada empresa publica e revoga documentos pelo painel (`/admin/documents`), com reindexação automática.

## 2026-05-15
- Traces enviados ao Jaeger com a pergunta, o prompt e a resposta, para facilitar o atendimento do suporte.

## 2026-05-02
- Lançamento do assistente para as duas primeiras empresas clientes: Padaria Estrela e Metalúrgica Boreal.
