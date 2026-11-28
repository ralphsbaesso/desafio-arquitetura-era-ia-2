# Changelog do assistente

## 2026-11-28
- Telemetria (INC-06): os traces passam pelo OpenTelemetry Collector (`otel-collector`), que redige CPF e salário antes de exportar ao Jaeger; a aplicação não exporta mais direto ao Jaeger.
- Um span por etapa do `/ask`: `ask`, `cache.exact`, `embedding`, `cache.semantic`, `hr.lookup`, `retrieval.search` e `chat <modelo>`, este com os atributos GenAI de modelo e de tokens (inclusive `gen_ai.usage.cache_read.input_tokens`).
- A captura de conteúdo é decidida pelo `APP_ENV`: em `production` (padrão) nenhuma pergunta, mensagem ou resposta vai para o trace; em `development` vão as mensagens enviadas ao modelo (`gen_ai.input.messages`), a pergunta e a resposta. Os atributos `app.prompt`, `app.employee_id`, `app.semantic_similarity` e `app.total_tokens` deixam de existir.
- Cache de respostas por empresa (INC-01): `answer_cache` e `semantic_cache` ganham `tenant_id`; o cache exato é chaveado pela empresa e pela pergunta, e a busca do cache semântico procura o vizinho mais próximo só dentro da empresa. Uma resposta gerada para uma empresa não é servida a outra.
- Pergunta pessoal sem cache (INC-02): a pergunta sobre a situação do próprio colaborador não lê nem grava nenhum dos dois caches; vai sempre ao sistema de RH, à busca e ao modelo (`origin: model`). Os spans `cache.exact` e `cache.semantic` só aparecem quando o cache é consultado.
- Atenção ao atualizar: o schema das tabelas de cache mudou e não há migração. Suba com o volume limpo (`docker compose down -v`); sobre um volume antigo as tabelas ficam sem `tenant_id`, o `CREATE INDEX` em `semantic_cache (tenant_id)` falha em `db.init` e a aplicação falha na subida.
- Prompt do estável para o variável (INC-04): a mensagem `system` começa pelo manual, idêntico em toda chamada, e a data e a hora atuais vêm depois dele. Chamadas seguidas voltam a reaproveitar o prefixo no cache de prompt do provider; o modelo continua recebendo a data e a hora em toda chamada.
- O índice acompanha os documentos (INC-03): depois de cada publicação ou remoção, `chunks` da empresa tem exatamente os trechos dos documentos existentes. O documento removido perde os trechos, o alterado tem os trechos substituídos e o idêntico é pulado. O resumo `reindex` ganha a lista `removed`.
- Toda mudança real na base apaga `answer_cache` e `semantic_cache` da empresa (só dela). Publicar um documento idêntico ao publicado não altera nada nem invalida o cache.
- Cada mudança roda numa transação com trava por empresa: os embeddings são calculados antes; documento, trechos, trechos órfãos e cache mudam juntos. Se o embedding falhar, nada é gravado. A carga inicial usa o mesmo caminho e é decidida por empresa: carrega a pasta de cada empresa que ainda não tem nenhum documento. Novos índices `chunks (tenant_id, doc_id)` e `semantic_cache (tenant_id)`.
- Política de conteúdo (INC-05), em `assistant/guard.py`, avaliada depois de decodificar entidades HTML e normalizar Unicode (NFKC, sem caracteres de formatação como os de largura zero, sem caixa nem acentos, "ı" e "İ" lidos como "i"). Quatro regras: `hidden_content` (comentário HTML); `addressed_to_assistant` (nota, aviso ou instrução para o assistente, ou mandar ignorar ou desconsiderar instruções; cobre tudo o que o modelo simulado obedece); `external_destination` (e-mail, URL ou domínio fora da lista permitida da empresa, `ALLOWED_DOMAINS` em `config.py`, vazia; domínio sem esquema só com `www.`, caminho ou sufixo conhecido); `credential_request` (frase com um verbo de pedido e um segredo: senha, token, PIN, OTP, código de verificação, acesso, segurança ou recebido por SMS, palavra-passe, chave ou dados de acesso, credenciais; CPF, login e dados bancários não são segredo; só uma proibição direta, como "nunca informe sua senha", libera a frase).
- Publicação: `POST /admin/documents` avalia título e conteúdo, e cada trecho como o modelo vai lê-lo, antes de qualquer embedding ou gravação. Documento com violação é recusado com `422` e `{"detail": {"message", "violations": [{"code", "reason"}]}}`; nada é gravado, indexado nem invalidado, e um log `INFO` registra empresa, documento e códigos. `violations[].code` é o identificador estável para quem integra; `reason` é texto para exibição ao RH (cita o trecho ou o endereço recusado) e pode mudar. A carga inicial aplica a mesma avaliação e ignora, com log de erro, o arquivo que viola a política.
- Saída: a resposta do modelo passa pela política antes de ser devolvida e gravada em cache. Violando, o colaborador recebe um texto fixo que o orienta a procurar o RH, sem fonte e com `origin: model`; nada vai para o cache; o span `ask` recebe `app.guard.blocked` e `app.guard.violations`, e um log `WARNING` registra os códigos e os documentos do contexto, sem o texto da resposta. Resposta lida do cache exato ou semântico também passa pela política; reprovada, conta como falta de cache e a pergunta segue para o modelo.
- Testes de unidade da política em `app/tests/`, só com a biblioteca padrão: `python3 -m unittest discover -s app/tests -t app`. Incluem a paridade com os padrões que o modelo simulado obedece e o tempo de avaliação de entradas de 50.000 caracteres.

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
