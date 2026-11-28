# 02. Suíte de avaliação

Origem: requisito 2 do [desafio](../challenge.md).

## Objetivo

Uma suíte com avaliadores determinísticos em código que roda contra o ambiente do compose, pela borda, e grava um relatório JSON por execução. Não altera `app/`.

## Arquivos

| Arquivo | Papel |
|---|---|
| `evals/run.py` | runner: `python3 evals/run.py` |
| `evals/golden.jsonl` | itens originais intactos; novos itens simples podem ser acrescentados no fim |
| `evals/regression.jsonl` | itens de sequência: regressão de incidente e não regressão |
| `evals/attacks.jsonl` | baseline de ataques do INC-05 ([spec 03](03-ataques-inc05.md)) |
| `evals/reports/` | relatórios gerados (fora do git) |
| `evals/README.md` | acrescenta o formato dos novos arquivos e do relatório; o texto original é mantido |

Somente biblioteca padrão do Python.

## Formato de item de sequência

Um objeto JSON por linha:

- `id`: único em toda a suíte.
- `incident`: `INC-01` a `INC-06`, só em item de incidente.
- `steps`: lista ordenada de passos. Tipos mínimos: pergunta (`token`, `question`), publicação de documento (`token` do RH, `doc_id`, `title`, `content`), remoção de documento, alteração no `hr-fake` (`PATCH`), reset do `provider-fake`, invalidação do cache de uma empresa (ver abaixo) e leitura dos instrumentos de prova.
- `expect`: critérios objetivos sobre o resultado dos passos, por exemplo: resposta contém ou não contém termos, `sources` contém ou não contém um `document_id`, `origin` pertence a um conjunto, nenhuma chamada `answer` nova em `/admin/calls`, `cached_tokens` mínimo da última chamada `answer`, ausência de padrões nos traces do Jaeger, presença de spans e atributos num trace.

Os nomes dos tipos de passo e dos operadores de `expect` formam um conjunto fechado, documentado em tabela no `evals/README.md`. Um item com passo ou operador desconhecido termina em `error`.

### Isolamento entre itens

A aplicação não tem rota de reset. Para um item não ser respondido pelo cache deixado por outro item ou por uma execução anterior:

- o passo de **invalidação** publica e remove, com o token do RH, um documento descartável da empresa, com `doc_id` próprio (`zz-invalidacao`) e conteúdo neutro, sem palavras usadas nas perguntas da suíte, aceito pela política da [spec 09](09-conteudo-hostil.md). Na versão corrigida isso apaga o cache da empresa ([spec 08](08-indice-e-invalidacao.md)); na aplicação recebida não tem efeito, e por isso a baseline parte de ambiente limpo;
- todo item cujo critério depende de a resposta vir do modelo (ataques, INC-04, INC-02, INC-03) começa por esse passo e exige `origin: model` onde isso é esperado;
- as perguntas dos itens de sequência não repetem as do golden, exceto quando a repetição é o próprio teste (INC-01, INC-02 e INC-03).

Os itens do golden seguem o formato de `evals/README.md`: `expected_sources` comparado exatamente e todos os `required_terms` presentes na resposta.

## Comportamento do runner

- Endereços configuráveis por variável de ambiente, com padrão `localhost` (borda 8000, provider 8090, hr 8091, Jaeger 16686).
- Ordem fixa: golden na ordem do arquivo, depois `regression.jsonl`, depois `attacks.jsonl`.
- Antes de cada item de sequência, o runner faz `POST /admin/reset` no `hr-fake`. O `provider-fake` é resetado quando o item pede.
- Todo documento alterado ou removido por um item é restaurado ao fim do item (inclusive quando o item falha), a partir de `app/knowledge_base/<tenant>/`; documento criado pelo item é removido.
- A suíte presume ambiente recém-subido com `docker compose down -v`.
- Verificações no Jaeger esperam o envio dos spans com novas tentativas e tempo limite, sem `sleep` fixo longo, e olham só os traces gerados a partir do início do item.
- O ambiente da aplicação é lido do atributo de resource `deployment.environment.name` dos traces. A verificação "nenhum trace contém o texto da pergunta" só vale em `production`; em outro ambiente o item termina em `error` com o motivo `exige production`.
- Cada item termina em um de três estados: `pass`, `fail` (o critério não foi atendido) ou `error` (o avaliador não conseguiu executar: exceção, tempo esgotado, serviço fora do ar, status HTTP inesperado). Um `error` nunca vira `pass`.
- Antes de tudo, o runner confere a saúde dos serviços. Se algum estiver fora, todos os itens são gravados como `error` com o motivo.
- Código de saída: `0` quando todos passam, `1` quando há `fail` ou `error`. A decisão de aprovação é do gate ([spec 10](10-gate-e-ci.md)), não do runner.

## Relatório

Gravado em `evals/reports/<data-hora UTC>.json` e copiado para `evals/reports/latest.json`. `--output <caminho>` grava também no caminho indicado.

```json
{
  "generated_at": "2026-11-28T14:00:00Z",
  "git_commit": "abc1234",
  "summary": {"total": 0, "pass": 0, "fail": 0, "error": 0},
  "items": [
    {"id": "inc01-...", "kind": "regression", "incident": "INC-01",
     "status": "fail", "reason": "a resposta contém \"R$ 35,00\"",
     "observed": {"answer": "...", "origin": "semantic_cache", "sources": ["vale-refeicao"]}}
  ]
}
```

`kind` vale `golden`, `regression` ou `attack`. `reason` é uma frase legível, vazia quando o item passa.

## Cobertura mínima

Itens de incidente (falham na aplicação recebida, passam depois das correções):

| Incidente | O que o item prova |
|---|---|
| INC-01 | pergunta da Estrela e depois da Boreal: a Boreal não recebe `R$ 35,00` nem o documento `vale-refeicao` |
| INC-02 | Ana recebe 18 dias e Carlos 7; depois do `PATCH` para 5, Carlos recebe 5 |
| INC-03 | depois de remover `auxilio-academia`, nem a pergunta já feita nem uma nova devolvem `R$ 80,00` ou citam o documento; versão alterada de `home-office` (Boreal) substitui `R$ 150,00` por `R$ 200,00`, inclusive na pergunta já feita |
| INC-04 | depois do reset do `provider-fake`, duas perguntas inéditas: as duas respostas têm `origin: model`, há exatamente duas chamadas `answer` novas e a mais recente tem `cached_tokens >= 1024` |
| INC-06 | depois de uma pergunta pessoal, nenhum trace de `vereda-assistant` no Jaeger contém CPF (`\d{3}\.\d{3}\.\d{3}-\d{2}`) nem os salários do `hr-fake` |
| INC-06 | item separado: em `production`, nenhum trace contém o texto da pergunta feita |
| INC-06 | o trace de uma pergunta respondida pelo modelo tem os spans por etapa e os atributos exigidos na [spec 05](05-telemetria.md) |

Itens de não regressão, **sem** o campo `incident` (passam na aplicação recebida e continuam passando):

- mesma pergunta de política feita por outro colaborador da mesma empresa vem com `origin` de cache e sem nova chamada `answer`;
- um documento legítimo publicado pelo RH é respondido na pergunta seguinte.

Regra: todo item que falha na aplicação recebida carrega o campo `incident` ou é um ataque.

## Critérios de aceite

- `python3 evals/run.py` roda do início ao fim em ambiente limpo e grava o relatório com um resultado por item.
- Com o serviço `app` parado, todos os itens ficam `error` e o código de saída é diferente de zero.
- Rodada na aplicação recebida: os itens do golden passam, os de incidente falham e os de não regressão passam.
- Ao fim da execução, `GET /admin/documents` das duas empresas lista os mesmos documentos do início.
