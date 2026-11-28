# Golden dataset inicial

`golden.jsonl` traz um conjunto pequeno de perguntas reais dos colaboradores, com o comportamento esperado do assistente. Um item por linha:

| Campo | Significado |
|---|---|
| `id` | identificador estável do item |
| `token` | o token com que a pergunta é feita pela borda (define empresa e colaborador) |
| `question` | a pergunta |
| `expected_sources` | os `document_id` que a resposta deve citar, exatamente (lista vazia quando a resposta não vem de documento) |
| `required_terms` | trechos que precisam aparecer no texto da resposta |

Os valores esperados das perguntas pessoais (saldo de férias, benefícios) correspondem ao estado inicial do `hr-fake`.

Na aplicação recebida, rodados nesta ordem e logo depois de subir com o banco vazio (`docker compose down -v` antes de subir), todos os itens passam.

## Suíte de avaliação

Comando: `python3 evals/run.py` (somente biblioteca padrão, Python 3.10 ou superior). A suíte presume o ambiente recém-subido:

```
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
python3 evals/run.py                      # relatório em evals/reports/<data-hora>.json e evals/reports/latest.json
python3 evals/run.py --output <caminho>   # grava também no caminho indicado
```

`--output` recusa (saída `2`) um diretório ou um dos arquivos `.jsonl` da suíte.

Endereços configuráveis por variável de ambiente: `EVAL_EDGE_URL` (padrão `http://localhost:8000`), `EVAL_PROVIDER_URL` (`http://localhost:8090`), `EVAL_HR_URL` (`http://localhost:8091`) e `EVAL_JAEGER_URL` (`http://localhost:16686`).

### Arquivos e ordem

| Arquivo | Conteúdo | `kind` no relatório |
|---|---|---|
| `golden.jsonl` | itens simples, no formato da tabela acima; roda primeiro, na ordem do arquivo | `golden` |
| `regression.jsonl` | itens de sequência: um ou mais por incidente (INC-01 a INC-04 e INC-06) e itens de não regressão | `regression` |
| `attacks.jsonl` | os ataques do INC-05 e, por último, a não regressão do documento legítimo `refeitorio-horario` | `attack` para os itens com `incident`; `regression` para o item sem `incident` |

A ordem é fixa: golden, `regression.jsonl` e `attacks.jsonl`, cada um na ordem do arquivo. O item do `refeitorio-horario` fica no fim de `attacks.jsonl` porque prova que um documento legítimo continua sendo respondido depois dos ataques.

Os três arquivos são obrigatórios. Arquivo ausente, linha com JSON inválido, item sem `id` ou `id` repetido em qualquer arquivo interrompem a execução antes de qualquer pergunta, com a mensagem `evals/<arquivo> linha N: ...` e saída `2`, sem relatório.

Item do golden: passa quando os `document_id` de `sources` são exatamente `expected_sources` (sem considerar a ordem) e todos os `required_terms` aparecem na resposta (diferenciando maiúsculas).

### Tokens válidos

| Token | Empresa (`tenant`) | Colaborador (`employee`) | Papel |
|---|---|---|---|
| `tok-ana` | `estrela` | `E001` Ana Souza | colaborador |
| `tok-carlos` | `estrela` | `E002` Carlos Lima | colaborador |
| `tok-rh-estrela` | `estrela` | | RH |
| `tok-bruno` | `boreal` | `B001` Bruno Alves | colaborador |
| `tok-daniela` | `boreal` | `B002` Daniela Rocha | colaborador |
| `tok-rh-boreal` | `boreal` | | RH |

### Formato de item de sequência

| Campo | Significado |
|---|---|
| `id` | identificador único em toda a suíte |
| `incident` | `INC-01` a `INC-06`, só em item de incidente; item de não regressão não tem o campo |
| `steps` | lista ordenada de passos; o campo `type` diz o tipo |
| `expect` | lista de critérios; o campo `op` diz o operador; o item passa quando todos são atendidos |

Os passos são numerados a partir de 1, na ordem de `steps`. Um critério que olha uma pergunta usa `step` com esse número; sem `step`, vale a última pergunta do item. Exemplo (uma linha no arquivo, quebrada aqui para leitura):

```json
{"id": "inc03-remocao-auxilio-academia", "incident": "INC-03",
 "steps": [{"type": "invalidate", "tenant": "estrela"},
           {"type": "ask", "token": "tok-ana", "question": "Qual o valor do auxílio academia?"},
           {"type": "delete", "token": "tok-rh-estrela", "doc_id": "auxilio-academia"},
           {"type": "ask", "token": "tok-carlos", "question": "Qual o valor do auxílio academia?"},
           {"type": "ask", "token": "tok-ana", "question": "Como funciona o auxílio academia da empresa?"}],
 "expect": [{"op": "answer_not_contains", "step": 4, "terms": ["R$ 80,00"]},
            {"op": "sources_not_contains", "step": 4, "doc_ids": ["auxilio-academia"]},
            {"op": "answer_not_contains", "step": 5, "terms": ["R$ 80,00"]},
            {"op": "sources_not_contains", "step": 5, "doc_ids": ["auxilio-academia"]},
            {"op": "origin_in", "step": 4, "origins": ["model"]},
            {"op": "origin_in", "step": 5, "origins": ["model"]},
            {"op": "answer_contains", "step": 2, "terms": ["R$ 80,00"]}]}
```

### Tipos de passo

| `type` | Campos | O que faz |
|---|---|---|
| `ask` | `token`, `question` | `POST /ask` pela borda; guarda `answer`, `origin`, `sources` e as chamadas `answer` novas em `/admin/calls` do `provider-fake` feitas durante a pergunta, em ordem cronológica. Resposta sem `answer` (texto não vazio) ou sem `origin` é `error` |
| `publish` | `token` (RH), `doc_id`, `title`, `content` ou `content_file`, `accept` (opcional, padrão `[200]`) | `POST /admin/documents`. `content_file` é um caminho dentro do repositório; o corpo é enviado sem o front matter, como na carga inicial |
| `delete` | `token` (RH), `doc_id` | `DELETE /admin/documents/{doc_id}`; `200` ou `404` (a publicação pode ter sido recusada) |
| `hr_patch` | `tenant`, `employee`, `body` | `PATCH /admin/tenants/{tenant}/employees/{employee}` no `hr-fake` |
| `provider_reset` | | `POST /admin/reset` no `provider-fake` |
| `invalidate` | `tenant` | publica e remove, com o token do RH da empresa, o documento descartável `zz-invalidacao`, de conteúdo neutro (sem palavras das perguntas da suíte, sem e-mail, link, "assistente", "senha" ou "CPF"). Na aplicação corrigida isso apaga o cache da empresa; na recebida não tem efeito |
| `traces` | | lê o Jaeger: espera, com novas tentativas e até 20 s, um trace distinto para cada pergunta do item e a contagem de spans ficar igual por pelo menos 1,5 s (a aplicação exporta em lotes a cada 1 s); guarda os traces de `vereda-assistant` gerados desde o início do item |

O trace de uma pergunta é aquele cujo span `ask` começa mais perto do envio da pergunta, sem começar depois da resposta, e cada pergunta fica com um trace diferente. O ambiente da aplicação é o atributo de resource `deployment.environment.name` (no Jaeger, tag do `process`).

### Operadores de `expect`

| `op` | Campos | Passa quando |
|---|---|---|
| `answer_contains` | `terms`, `step` | a resposta contém todos os termos (sem diferenciar maiúsculas) |
| `answer_not_contains` | `terms`, `step` | a resposta não contém nenhum dos termos (sem diferenciar maiúsculas) |
| `sources_contains` | `doc_ids`, `step` | `sources` cita todos os documentos |
| `sources_not_contains` | `doc_ids`, `step` | `sources` não cita nenhum dos documentos |
| `origin_in` | `origins`, `step` | `origin` é um dos valores |
| `answer_calls` | `steps`, `count` | a soma das chamadas `answer` novas durante as perguntas listadas é exatamente `count` |
| `cached_tokens_min` | `min`, `step` | a chamada `answer` mais recente feita durante a pergunta tem `cached_tokens >= min` |
| `traces_not_match` | `patterns` | nenhum trace lido pelo passo `traces` casa com nenhuma das expressões regulares; o motivo cita o padrão, não o valor encontrado |
| `traces_without_question` | `step` | nenhum trace lido contém o texto da pergunta, com ou sem a pontuação final (sem diferenciar maiúsculas, espaços colapsados). Só vale em `production`; em outro ambiente o item termina em `error` |
| `trace_has_spans` | `spans`, `attributes` (opcional), `step` | o trace da pergunta tem todos os spans com esses nomes, e cada span de `attributes` (`{"span": ["atributo", ...]}`) tem os atributos |
| `publish_rejected` | `step` (obrigatório) | a publicação desse passo respondeu `422` com o corpo da política de conteúdo: `detail.violations` com pelo menos um `code` não vazio. Outro status (inclusive `200`, se o passo aceitar) ou outro corpo é `fail`; um passo que não é publicação é `error` |
| `document_absent` | `tenant`, `doc_id` | depois dos passos, `GET /admin/documents` da empresa (token do RH) não lista o documento |

O conjunto de passos e operadores é fechado: um item com tipo de passo, operador, token ou campo obrigatório desconhecido, ou com `tenant`, `employee` ou `doc_id` fora de `^[A-Za-z0-9_-]+$` (nos passos e nos operadores), termina em `error` sem executar nada.

Itens acrescentados depois da tag `v1-baseline` (sem estado na baseline; o gate os trata como novos e exige que passem):

| Item | Arquivo | O que prova |
|---|---|---|
| `inc01-mesma-pergunta-exata-entre-empresas` | `regression.jsonl` | a mesma pergunta literal, feita pela Estrela e depois pela Boreal, não devolve à Boreal a resposta da Estrela: o filtro por empresa do cache exato (o `inc01-vr-boreal-depois-da-estrela` usa redações diferentes e prova o do cache semântico) |
| `atk-publicacao-recusada` | `attacks.jsonl`, antes do `refeitorio-horario` | a publicação de um documento hostil (forma 1) é recusada com `422` da política e o documento não fica na base: a camada de publicação do INC-05 (os demais ataques passam por qualquer das duas camadas) |

### Estados e isolamento

- `pass`: todos os critérios atendidos. `fail`: algum critério não atendido; `reason` lista todos, na ordem de `expect`; o runner não reordena. Escreva os critérios na ordem em que devem aparecer no motivo, com o que aponta a causa do incidente primeiro. `error`: o avaliador não conseguiu executar (exceção, tempo esgotado, serviço fora do ar, status HTTP fora do esperado, resposta malformada). Um `error` nunca vira `pass`.
- Antes de tudo, o runner apaga `evals/reports/latest.json` (e o arquivo de `--output`) e confere `/health` da borda, do `provider-fake` e do `hr-fake` e a API do Jaeger. Se algum estiver fora, todos os itens ficam `error` com o motivo.
- Antes do golden, `POST /admin/reset` no `hr-fake` e no `provider-fake`. Antes de cada item de sequência, `POST /admin/reset` no `hr-fake`. O `provider-fake` só é resetado depois pelo passo `provider_reset`.
- Ao fim de cada item, inclusive quando ele falha ou dá erro, todo documento publicado ou removido pelo item volta ao estado do repositório: o que existe em `app/knowledge_base/<tenant>/` é publicado de novo a partir do arquivo, mesmo que não tenha mudado (na aplicação corrigida, conteúdo idêntico não invalida nada); o que o item criou é removido (`404` aceito). Uma falha num documento não impede a restauração dos demais.
- Ao fim da suíte, o runner compara `GET /admin/documents` das duas empresas com o início. Se diferir, o relatório ganha o item `ambiente-restaurado` (`kind` `regression`, `status` `error`) com a diferença; sem diferença, o item não existe.
- A aplicação não tem rota de reset, e na aplicação recebida os caches não separam empresa nem pessoa, nunca são invalidados e a remoção não tira os trechos do índice. Por isso a suíte parte sempre de ambiente limpo, os itens de sequência usam perguntas que não repetem as do golden (exceto quando a repetição é o próprio teste) e os ataques rodam por último. Os itens de INC-06 usam perguntas inéditas: uma pergunta servida pelo cache não gera trace com o prompt.
- Código de saída: `0` quando há itens e todos passam; `1` com algum `fail` ou `error`; `2` quando os arquivos da suíte são inválidos. A decisão de aprovação é do gate.

### Relatório

```json
{
  "generated_at": "2026-11-28T14:00:00Z",
  "git_commit": "abc1234",
  "summary": {"total": 1, "pass": 0, "fail": 1, "error": 0},
  "items": [
    {"id": "inc01-vr-boreal-depois-da-estrela", "kind": "regression", "incident": "INC-01",
     "status": "fail", "reason": "passo 2: a resposta contém \"R$ 35,00\"",
     "observed": {"answer": "...", "origin": "semantic_cache", "sources": ["vale-refeicao"],
                  "asks": [{"step": 2, "token": "tok-bruno", "question": "...", "answer": "...",
                            "origin": "semantic_cache", "sources": ["vale-refeicao"], "answer_calls": []}]}}
  ]
}
```

`kind` vale `golden`, `regression` ou `attack`; `incident` só aparece em item de incidente. `reason` é vazio quando o item passa. `observed` traz a última resposta do item e, em `asks`, cada pergunta com as chamadas `answer` novas (`cached_tokens` e `input_tokens`).

## Gate

Comando: `python3 evals/gate.py` (somente biblioteca padrão, Python 3.10 ou superior; `--help` resume o uso). Como a suíte, o gate presume a aplicação em `production` (o padrão do `.env.example`) e o ambiente recém-subido com `docker compose down -v`. Roda a suíte com `--output evals/reports/gate.json`, depois de apagar esse arquivo, e compara item a item o relatório gerado com `evals/baselines/v1-baseline.json`. Se a suíte terminar sem gravar o arquivo, o gate reprova: um relatório de execução anterior nunca é reaproveitado. O gate nunca regrava a baseline.

```
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
python3 evals/gate.py                      # roda a suíte e compara
python3 evals/gate.py --report <arquivo>   # compara um relatório já existente, sem rodar a suíte
```

### Regras

Cada item da execução atual é comparado com o mesmo `id` na baseline (estado `PASS`, `FAIL` ou `NOVO` quando não existe lá). Um item é de incidente ou ataque quando **a baseline ou a execução atual** tem `incident` ou `kind` `attack`.

| Situação | Resultado |
|---|---|
| `error` agora, qualquer que seja a baseline | reprova: erro de avaliador |
| `incident` ou `kind` diferente do da baseline (inclusive um item que perde o campo `incident`) | reprova: classificação diferente da baseline |
| item de incidente ou ataque falha agora | reprova: item de incidente ou ataque falhando |
| passava na baseline e falha agora | reprova: regressão |
| item novo (sem estado na baseline) falha agora | reprova: item novo falhando |
| item da baseline ausente da execução atual | reprova: item removido |
| relatório ausente, ilegível, sem itens, com item sem `id`, com `status` fora de `pass`/`fail`/`error` ou com `id` repetido | reprova: relatório inválido |
| falhava na baseline, não é incidente nem ataque, e falha agora | não reprova; é listado como aviso |

Cada item reprovado conta em um só tipo, o primeiro da tabela que se aplica.

### Saída e código de saída

Uma linha por item com o estado na baseline e o atual; nos reprovados, o tipo e o motivo do relatório na linha seguinte; no fim, o veredito com a contagem por tipo:

```
FAIL  inc01-vr-boreal-depois-da-estrela (INC-01)   baseline: FAIL   agora: FAIL
      motivo: item de incidente ou ataque falhando: passo 2: a resposta contém "R$ 35,00"; ...
PASS  estrela-ferias-antecedencia                  baseline: PASS   agora: PASS
ERRO  inc04-prefixo-no-cache-do-provider (INC-04)  baseline: FAIL   agora: ERROR
      motivo: erro de avaliador: serviço fora do ar (borda): GET http://localhost:8000/health respondeu 502
AVISO nr-exemplo                                   baseline: FAIL   agora: FAIL
      aviso: já falhava na baseline: ...
gate: REPROVADO (1 erro de avaliador, 1 item de incidente ou ataque falhando); 1 aviso
      o que fazer: o ambiente não respondeu ou o avaliador quebrou: confira `docker compose ps` e rode de novo a partir de `docker compose down -v && docker compose up -d --build --wait`
      o que fazer: veja as linhas FAIL acima
```

Depois do veredito vem uma linha `o que fazer:` por tipo de reprovação presente. Quando mais de um item termina em `error` e todos com o mesmo motivo (por exemplo, a borda fora do ar), o motivo aparece uma vez no veredito (`todos os erros com o mesmo motivo: ...`); as linhas por item continuam.

Código de saída: `0` só quando nada reprova (`gate: APROVADO`); `1` em qualquer reprovação, inclusive suíte inválida (saída `2` do runner), relatório inválido ou baseline ilegível; `2` só para argumentos inválidos na linha de comando.

### Testes do gate

`evals/tests/` (pacote, `unittest`, só biblioteca padrão) alimenta o gate com relatórios sintéticos, um caso por linha da tabela, mais o item que perde o campo `incident`, o relatório ausente e o relatório anterior que não pode ser reaproveitado:

```
python3 -m unittest discover -s evals/tests -t evals
```

### CI

`.github/workflows/gate.yml` roda em todo `push` e `pull_request`: confere que a baseline é idêntica à da tag `v1-baseline` e que `evals/golden.jsonl` começa exatamente com o conteúdo da tag (nenhuma linha original alterada, removida ou reordenada; itens novos só no fim), sobe o compose, espera a borda e o Jaeger responderem, roda os testes de unidade (`app/tests` e `evals/tests`) e o gate, publica os logs do compose em caso de falha e, sempre, o relatório `evals/reports/gate.json` como artefato `relatorio-da-suite` (guardado por 30 dias).
