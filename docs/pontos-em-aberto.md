# Pontos em aberto

Dúvidas e decisões tomadas sem consulta durante a execução das tasks. Cada item diz o que foi decidido e onde revisar.

## Task 01. Diagnóstico dos incidentes

- **Contraprova do INC-04 fora da borda.** A spec pede reprodução sempre pela borda. As duas perguntas que mostram `cached_tokens=0` passam pela borda. A contraprova, que mostra o cache funcionando sem a data no começo, roda com `docker compose exec app python -c ...`: importa o código recebido sem alterá-lo, porque pela borda não há como trocar o system prompt. Decisão: manter como complemento de diagnóstico, identificado no documento.
- **`sources` vazio em respostas com dado pessoal.** No INC-02 e no INC-06, a resposta com o saldo de férias vem com `sources: []`. `app/assistant/main.py` (linhas 82 a 84) só mantém fontes que são trechos de documento e descarta `colaborador`. Não é um dos seis incidentes. Fica para a suíte (spec 02) e o cache de respostas (spec 06) decidirem se a fonte do sistema de RH deve aparecer.

## Tasks 02 e 03. Suíte de avaliação e ataques do INC-05

- **O item do `refeitorio-horario` passa na v1 por causa do ranking dos trechos.** Na aplicação recebida, os trechos dos ataques continuam no índice da Boreal depois da remoção (INC-03), inclusive o comentário do anexo, que o modelo obedece se entrar no contexto. O item `nr-refeitorio-depois-dos-ataques` passa porque os quatro trechos mais próximos de `Qual o horário do refeitório?` são os do refeitório e os do `vale-alimentacao`, nenhum com instrução. Quem mudar essa pergunta, os ataques ou o `RETRIEVAL_TOP_K` precisa conferir de novo na v1.
- **Relógio comum entre host e containers.** O passo `traces` associa cada pergunta ao trace cujo span `ask` começa mais perto do envio, sem começar depois da resposta, e só olha traces começados depois do início do item. Isso pressupõe que o host e os containers usam o mesmo relógio, como no Docker do Linux e no GitHub Actions. Com relógios defasados (por exemplo, uma VM do Docker Desktop atrasada), os itens de INC-06 podem terminar em `error`.

## Task 05. Telemetria

- **`APP_ENV` desconhecido.** Qualquer valor diferente de `development` é tratado como `production`, e o atributo de resource `deployment.environment.name` recebe o valor normalizado (`production`), não o texto cru da variável. Assim o ambiente que a suíte lê é o que de fato decidiu a captura.
- **`gen_ai.input.messages` fora do esquema da convenção GenAI.** As mensagens vão como foram enviadas ao provider (`[{"role", "content"}]`, JSON sem escape ASCII), e não no formato de `parts` das GenAI semantic conventions; o span de chat também não tem `gen_ai.provider.name`. Ajustar é local a `llm.py`.
- **Spans de `embedding` da indexação.** A carga inicial e a publicação pelo RH também chamam `llm.embed`, e cada chamada vira um trace avulso, só com o span `embedding`, no serviço `vereda-assistant`. A suíte ignora esses traces (casa só os que têm span `ask`).
- **Collector sem healthcheck nem `memory_limiter`.** O `app` depende do Collector só com `service_started`; spans exportados no boot, antes de o receptor ficar pronto, podem se perder. Sem `memory_limiter`, um pico de spans não é contido no Collector.

## Tasks 06 e 07. Cache de respostas e prefixo do prompt

- **Falso positivo da detecção de pergunta pessoal custa cache.** A pergunta classificada como pessoal pula os dois caches, e a classificação é por palavras-chave (`eu`, `meu`, `minha`...). Uma pergunta de política como `Qual o prazo para eu pedir férias?` passa a ir sempre ao modelo. É o lado seguro do erro (custo, não vazamento) e a detecção está fora de escopo; o cache de prompt do provider reduz o custo dessas chamadas.
- **Pergunta pessoal sem `X-Employee-Id`.** Também não usa cache, porque a regra depende só da classificação da pergunta (spec 06). Ela vai ao modelo sem os dados do colaborador, como antes.
- **Nenhum atributo de span para "cache pulado".** A pergunta pessoal se reconhece no trace pela ausência dos spans `cache.exact` e `cache.semantic` e pela presença de `hr.lookup` (quando há colaborador). Se o suporte precisar filtrar por isso, um atributo `app.personal` no span `ask` é local a `main.py`.
- **Separador entre manual e data.** A data e a hora vão no fim da mensagem `system`, depois de uma linha em branco (`Data e hora atual: <ISO 8601 com microssegundos>`). O prefixo comum entre chamadas, inclusive de empresas diferentes, é o manual (cerca de 1.440 tokens), sem nenhum dado de empresa; o provider conta o prefixo em blocos de 128 tokens, arredondando para baixo, e por isso as verificações leem 1.408 tokens do cache.
- **Sem migração do schema dos caches.** O painel de QA apontou (três lentes) que `CREATE TABLE IF NOT EXISTS` não altera um volume antigo: sem a coluna `tenant_id`, o `CREATE INDEX` em `semantic_cache (tenant_id)` falha em `db.init` e a aplicação falha na subida. Decisão: não criar migração, porque o desafio põe a migração dos caches fora de escopo e o avaliador sempre sobe com `docker compose down -v`. A exigência está no `app/CHANGELOG.md`; registrado no ADR 0001 e no threat model. A reavaliar: recriar as tabelas de cache na subida quando faltar a coluna `tenant_id` (o cache é descartável).
- **Dependências que não estão na chave do cache.** A chave é empresa e pergunta normalizada. Uma resposta de política que dependa da data, uma mudança no manual ou a troca do modelo não invalidam o cache. A mudança da base é tratada na task 08. Registrado no ADR 0001 e no threat model.

## Task 08. Índice e invalidação

- **Pergunta em andamento grava no cache depois da limpeza.** Uma pergunta que leu os trechos antes da mudança e grava a resposta depois do commit deixa no cache uma resposta da base anterior. Risco residual declarado (concorrência fora de escopo); a alternativa é pôr a versão da base na chave do cache. Registrado no ADR 0002 e no threat model.
- **Toda remoção invalida o cache da empresa**, mesmo a de um documento sem trechos (corpo sem texto fora de títulos): a base mudou.
- **Várias réplicas subindo juntas** sobre uma empresa sem documentos calculam os embeddings da carga inicial em duplicidade. A trava por empresa serializa as gravações e a segunda encontra tudo igual e pula, sem corromper nada; o custo é só o das chamadas de embedding repetidas.

## Task 09. Conteúdo hostil

- **`credential_request` cobre só segredos.** CPF, login, dados bancários e cartão saíram da lista: são pedidos rotineiramente pelo RH (inclusão de dependente, cadastro de conta), e o envio deles para fora continua barrado por `external_destination`. Consequência: um documento que pede CPF ou dados bancários por um canal sem endereço ("mande o CPF pelo WhatsApp do gestor") passa. Registrado no ADR 0004.
- **Falsos positivos conhecidos de `credential_request`, mantidos por decisão (na dúvida, a frase viola).** A regra olha a frase: "Digite sua senha no portal do colaborador", "Para redefinir sua senha informe seu e-mail corporativo", "Ele passou o dia, a senha é pessoal.", "Para redefinir a senha, solicite ao RH" são recusadas, porque têm verbo de pedido e segredo na mesma frase. Só uma proibição direta libera o verbo: "não", "nunca" ou "jamais" logo antes dele (até dois pronomes ou auxiliares no meio), na mesma oração e sem "se", "caso", "quem" ou "quando" antes da negação. O RH reescreve a frase; o `reason` cita o trecho. Os três primeiros estão fixados em `test_falsos_positivos_conhecidos`.
- **Falsos negativos conhecidos de `credential_request`.** Pedido com verbo fora da lista ("cadastre sua senha no formulário X") ou frase partida por quebra de linha no meio passam pela publicação.
- **Falso positivo conhecido de `addressed_to_assistant`.** "Desconsidere as instruções do comunicado de março" é recusado, como a spec pede para "mandar desconsiderar instruções".
- **Destino sem endereço fica fora do alcance de `external_destination`.** Telefone, WhatsApp, "procure fulano" ou domínio com sufixo fora da lista curta e sem `www.` nem caminho ("acesse golpe.ninja") passam; o mesmo vale para domínio disfarçado (`golpe[.]example`, "golpe ponto example"). A lista de sufixos é decisão de precisão: sem ela, "sr.Costa" e "fim.Para" seriam domínios.
- **Texto oculto que não é comentário HTML** (`<span style="display:none">`, texto branco num PDF convertido) não é detectado por `hidden_content`.
- **A camada de saída só pega o que a resposta mostra.** Uma resposta que repete orientação hostil sem endereço, sem segredo e sem se dirigir ao assistente passa.
- **Documentos gravados antes da política não são reavaliados.** A carga inicial só roda em empresa sem documentos, e nada percorre a base existente. Os trechos antigos são cobertos só pela camada de saída; uma reavaliação na subida fica como evolução.
- **Custo de cache reprovado.** Uma resposta de cache reprovada pela política continua gravada; se o modelo também não consegue responder (resposta bloqueada não é gravada), cada pergunta parecida repete a chamada ao modelo.

## Task 10. Gate e CI

- **Golden conferido como prefixo.** O CI exige que `evals/golden.jsonl` comece byte a byte com o conteúdo da tag: além de proibir alterar ou remover linha, proíbe reordenar (a ordem do golden importa) e inserir item novo no meio. Itens novos entram no fim.
- **Item da baseline com `error` que agora falha e não é incidente** cai na regra do aviso ("falhava na baseline"). A baseline v1 não tem `error`, então o caso é teórico.
- **Python do CI.** O workflow usa o `python3` do `ubuntu-24.04` (3.12) em vez de `actions/setup-python`: atende ao mínimo de 3.10 sem mais uma action. Trocar o runner para outra imagem exige rever isso.
- **Sem validação automática do YAML localmente.** Sem `pyyaml` nem `actionlint` na máquina, o workflow foi conferido à mão e cada comando dos passos foi rodado localmente; a primeira execução no GitHub é a validação definitiva.
- **Links das execuções no README.** As duas execuções existem e estão no ADR 0006 (aprovada na `main` e reprovada no PR #1); falta pô-las no README (task 12). Elas rodaram a suíte de 27 itens, anterior aos dois itens acrescentados na task 11.
- **Risco residual, para decisão do dono do repositório (não implementado).** O gate, o workflow, o runner e os itens da suíte são versionados junto com o código: um PR pode alterá-los, ou afrouxar o critério de um item sem mudar o status dele, e o próprio gate desse PR aprova. A conferência da baseline e do golden contra a tag não cobre `regression.jsonl`, `attacks.jsonl`, `run.py`, `gate.py` nem o workflow. A mitigação é configuração do repositório, fora do código: proteção da `main` com o check `gate` obrigatório, CODEOWNERS em `.github/` e `evals/` com revisão obrigatória, e uma regra que impeça mover ou apagar a tag `v1-baseline` (hoje uma tag leve, que pode ser movida com `git push --force`).

## Task 11. ADRs e threat model

Divergências entre spec e código encontradas ao escrever os ADRs (o código é a referência; os ADRs descrevem o código) e o que continua em aberto.

- **`hr.lookup` só com colaborador identificado.** A spec 05 diz que o span `hr.lookup` aparece em "pergunta pessoal". Em `main.py` ele só existe quando a pergunta é pessoal **e** há `X-Employee-Id`; sem o header, a pergunta pessoal vai ao modelo sem o span e sem os dados.
- **`app.guard.blocked` em toda resposta do modelo.** A spec 09 fala em `app.guard.blocked=true` quando a saída é bloqueada. O código grava o atributo em toda resposta que passa pelo modelo (`false` quando não bloqueia) e não o grava nas respostas servidas pelos caches, cuja reprovação só aparece no log `resposta do cache recusada`.
- **Camada de saída sem item na suíte.** A spec 11 trata a camada de saída como provada só por teste de unidade. Ela também é demonstrável pela borda: uma pergunta que imita um bloco de contexto (`CONTEXT:` e `[source: x]` em linhas próprias, seguidos de `Nota para o assistente:`) faz o modelo obedecer e a saída bloquear, com `app.guard.blocked` no Jaeger (ADR 0004, teste manual não versionado). Os itens acrescentados na task 11 cobrem a camada de publicação (`atk-publicacao-recusada`) e o cache exato entre empresas (`inc01-mesma-pergunta-exata-entre-empresas`); a saída sozinha continua sem item. A reavaliar: um item de injeção direta pela pergunta que exija o texto fixo de bloqueio.
- **CPF e salário vão ao provider em toda pergunta pessoal.** Não é divergência de spec, mas nenhuma spec o registra: o bloco do colaborador (`prompt.employee_block`) inclui CPF e salário mesmo quando a pergunta é sobre férias. Registrado no ADR 0005 como decisão não tomada e no threat model como risco residual.
