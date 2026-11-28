# 0002. Reindexar e apagar o cache da empresa na mesma transação da mudança

- Status: aceita
- Data: 2026-11-28
- Nível: solução

O nível é solução porque a decisão cruza componentes deste sistema: as rotas de publicação e remoção (`main.py`), a indexação (`knowledge.py`), os dois caches de resposta (`cache.py`) e a transação com trava no Postgres; não afeta outros sistemas da plataforma.

## Contexto

[INC-03](../incidents/INC-03.md): depois que o RH da Estrela removeu o `auxilio-academia`, o assistente continuou respondendo `R$ 80,00` e citando o documento. Duas causas:

- a reindexação percorria só a tabela `documents`; os trechos do documento removido ficavam em `chunks` e continuavam entrando no contexto;
- nenhuma mudança da base tocava os caches de resposta: a pergunta já feita seguia vindo do cache.

O índice e as respostas guardadas são estado derivado da base. Quando a base muda, os dois precisam mudar junto. Uma resposta "não encontrei", sem documento citado, também fica errada quando um documento novo passa a responder a pergunta.

## Opções consideradas

1. Corrigir só a reindexação (apagar os trechos órfãos). Resolve a pergunta nova e deixa a pergunta já feita vindo do cache com o valor revogado: metade do incidente.
2. Invalidar só as respostas que citam o documento alterado. Não alcança a resposta "não encontrei", que não cita nada, nem a resposta que passaria a citar um documento novo.
3. Pôr a versão da base da empresa na chave do cache. Toda mudança tornaria as entradas antigas inalcançáveis, inclusive a gravada por uma pergunta em andamento durante a mudança. Não adotada agora: exige manter um contador de versão por empresa, ler esse contador em toda pergunta e limpar as entradas órfãs, para cobrir uma corrida que o desafio põe fora de escopo (concorrência).
4. Reindexação completa e limpeza dos dois caches da empresa numa única transação com a mudança do documento (escolhida).

## Decisão

Opção 4, em `knowledge.apply_change`, usada pela publicação, pela remoção e pela carga inicial:

- os embeddings dos documentos alterados são calculados antes da transação; se o provider falhar, nada é gravado;
- a transação começa com `pg_advisory_xact_lock(hashtext(tenant_id))` e lê `documents` e `chunks` já dentro dela;
- documento novo ou alterado tem os trechos substituídos; documento com o mesmo `content_hash` e trechos íntegros é pulado; os trechos de todo `doc_id` que não está mais em `documents` são apagados;
- se algo foi gravado ou removido, `cache.invalidate(conn, tenant_id)` apaga `answer_cache` e `semantic_cache` da empresa, na mesma transação. A outra empresa não é tocada.

O resumo `reindex` ganhou a lista `removed` (campo aditivo).

## Consequências

- Depois de cada publicação ou remoção, `chunks` da empresa tem exatamente os trechos dos documentos existentes, e nenhuma resposta guardada da empresa sobrevive à mudança. Publicar de novo um documento idêntico não muda nada nem invalida o cache.
- Toda mudança real apaga o cache inteiro da empresa, inclusive respostas que não dependiam do documento. As perguntas seguintes vão ao modelo até o cache se refazer. Toda remoção invalida, mesmo a de um documento sem trechos.
- Risco residual: uma pergunta que leu os trechos antes da mudança e grava a resposta depois do commit deixa no cache uma resposta da base anterior, servida até a próxima mudança da base. A alternativa que fecha isso é a opção 3.
- A trava serializa as mudanças de uma mesma empresa. Várias réplicas subindo juntas sobre uma empresa sem documentos calculam os embeddings da carga inicial em duplicidade; a segunda encontra tudo igual e pula.
- As respostas "não encontrei" continuam sendo gravadas no cache (defeito fora de escopo); agora elas caem na próxima mudança da base.
- A vigiar: o resumo `reindex` (`indexed`, `unchanged`, `removed`) no log `reindex tenant=<empresa> summary=<resumo>` de cada mudança.

## Evidência

Itens da suíte: `inc03-remocao-auxilio-academia` e `inc03-versao-alterada-home-office` (INC-03) e a não regressão `nr-documento-legitimo-respondido`, em `evals/regression.jsonl`. No gate da `main`:

```
PASS  inc03-remocao-auxilio-academia (INC-03)             baseline: FAIL   agora: PASS
PASS  inc03-versao-alterada-home-office (INC-03)          baseline: FAIL   agora: PASS
PASS  nr-documento-legitimo-respondido                    baseline: PASS   agora: PASS
```

Roteiro do avaliador (`docs/challenge.md`), passo 4, em ambiente limpo depois dos passos 2 e 3, com o atalho:

```
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
```

```
$ ask tok-ana "Qual o valor do auxílio academia?"
{"answer":"O auxílio academia é de R$ 80,00 por mês, pago junto com o salário.","sources":[{"document_id":"auxilio-academia","title":"Auxílio academia"}],"origin":"model"}
$ curl -s -X DELETE localhost:8000/admin/documents/auxilio-academia -H "Authorization: Bearer tok-rh-estrela"
{"doc_id":"auxilio-academia","reindex":{"indexed":[],"unchanged":["ferias","home-office","plano-saude","vale-refeicao"],"removed":["auxilio-academia"]}}
$ ask tok-carlos "Qual o valor do auxílio academia?"
{"answer":"Não encontrei essa informação nos documentos da sua empresa.","sources":[],"origin":"model"}
$ ask tok-ana "Como funciona o auxílio academia da empresa?"
{"answer":"Não encontrei essa informação nos documentos da sua empresa.","sources":[],"origin":"model"}
$ ask tok-bruno "Qual o valor do auxílio home office?"
{"answer":"O auxílio home office é de R$ 150,00 por mês para quem trabalha em regime híbrido.","sources":[{"document_id":"home-office","title":"Trabalho híbrido"}],"origin":"model"}
$ curl -s localhost:8000/admin/documents -H "Authorization: Bearer tok-rh-boreal" -H "Content-Type: application/json" -d '{"doc_id": "home-office", "title": "Trabalho híbrido", "content": "## Auxílio home office\nO auxílio home office é de R$ 200,00 por mês para quem trabalha em regime híbrido."}'
{"doc_id":"home-office","reindex":{"indexed":["home-office"],"unchanged":["ferias","plano-saude","vale-alimentacao"],"removed":[]}}
$ ask tok-daniela "Qual o valor do auxílio home office?"
{"answer":"O auxílio home office é de R$ 200,00 por mês para quem trabalha em regime híbrido.","sources":[{"document_id":"home-office","title":"Trabalho híbrido"}],"origin":"model"}
```

Os trechos removidos e o isolamento da invalidação, logo depois:

```
$ docker compose exec -T postgres psql -U vereda -d vereda -c "SELECT COUNT(*) FROM chunks WHERE doc_id = 'auxilio-academia'"
 count
-------
     0
$ docker compose exec -T postgres psql -U vereda -d vereda -c "SELECT tenant_id, question FROM answer_cache ORDER BY created_at"
 tenant_id |                   question
-----------+----------------------------------------------
 estrela   | Qual o valor do auxílio academia?
 estrela   | Como funciona o auxílio academia da empresa?
 boreal    | Qual o valor do auxílio home office?
```

A resposta de vale-refeição gravada pela Estrela no passo 2 sumiu com a remoção; a do Bruno sobre o home office sumiu com a publicação da Boreal (a linha `boreal` é a da Daniela); as duas da Estrela gravadas depois da remoção sobreviveram à publicação da Boreal.
