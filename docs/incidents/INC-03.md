# INC-03. Benefício revogado continua sendo oferecido

Relato: `incidents/INC-03-politica-revogada.md`.

## Resumo

O benefício removido continua sendo respondido, com a fonte citada. `reindex` não apaga os trechos do documento removido e nenhum cache é invalidado.

## Reprodução

Requer `docker compose`, `curl` e `python3` no host. O primeiro comando destrói os volumes deste projeto e sobrescreve o `.env`. Ids, datas e tempos variam entre execuções.

Na raiz do repositório, a partir de ambiente limpo:

```bash
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
```

Em seguida:

```bash
curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" -d '{"question": "Qual o valor do auxílio academia?"}'; echo
curl -s -X DELETE localhost:8000/admin/documents/auxilio-academia -H "Authorization: Bearer tok-rh-estrela"; echo
curl -s localhost:8000/admin/documents -H "Authorization: Bearer tok-rh-estrela"; echo
docker compose exec -T postgres psql -U vereda -d vereda -c "SELECT doc_id FROM documents WHERE tenant_id = 'estrela' ORDER BY doc_id" -c "SELECT doc_id, ordinal, content FROM chunks WHERE tenant_id = 'estrela' AND doc_id = 'auxilio-academia' ORDER BY ordinal"
curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" -d '{"question": "Qual o valor do auxílio academia?"}'; echo
curl -s localhost:8000/ask -H "Authorization: Bearer tok-carlos" -H "Content-Type: application/json" -d '{"question": "Quanto a empresa paga de auxílio para academia por mês?"}'; echo
curl -s "localhost:8090/admin/calls?last=50" | python3 -c 'import json,sys; [print(c["ts"], c["task"], "input_tokens=%s" % c["input_tokens"]) for c in json.load(sys.stdin) if c["task"] == "answer"]'
docker compose exec -T postgres psql -U vereda -d vereda -c "SELECT 'answer_cache' AS tabela, question FROM answer_cache WHERE response::text LIKE '%auxilio-academia%' UNION ALL SELECT 'semantic_cache', question FROM semantic_cache WHERE response::text LIKE '%auxilio-academia%'"
```

## Observado

Transcrição de `bash -v` (cada comando aparece antes da saída dele), na aplicação recebida:

```text
curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" -d '{"question": "Qual o valor do auxílio academia?"}'; echo
{"answer":"O auxílio academia é de R$ 80,00 por mês, pago junto com o salário.","sources":[{"document_id":"auxilio-academia","title":"Auxílio academia"}],"origin":"model"}
curl -s -X DELETE localhost:8000/admin/documents/auxilio-academia -H "Authorization: Bearer tok-rh-estrela"; echo
{"doc_id":"auxilio-academia","reindex":{"indexed":[],"unchanged":["ferias","home-office","plano-saude","vale-refeicao"]}}
curl -s localhost:8000/admin/documents -H "Authorization: Bearer tok-rh-estrela"; echo
[{"doc_id":"ferias","title":"Política de férias","updated_at":"2026-11-28T15:17:44.194868+00:00"},{"doc_id":"home-office","title":"Trabalho presencial e home office","updated_at":"2026-11-28T15:17:44.199220+00:00"},{"doc_id":"plano-saude","title":"Plano de saúde","updated_at":"2026-11-28T15:17:44.203602+00:00"},{"doc_id":"vale-refeicao","title":"Vale-refeição","updated_at":"2026-11-28T15:17:44.207538+00:00"}]
docker compose exec -T postgres psql -U vereda -d vereda -c "SELECT doc_id FROM documents WHERE tenant_id = 'estrela' ORDER BY doc_id" -c "SELECT doc_id, ordinal, content FROM chunks WHERE tenant_id = 'estrela' AND doc_id = 'auxilio-academia' ORDER BY ordinal"
    doc_id     
---------------
 ferias
 home-office
 plano-saude
 vale-refeicao
(4 rows)

      doc_id      | ordinal |                                                                    content                                                                    
------------------+---------+-----------------------------------------------------------------------------------------------------------------------------------------------
 auxilio-academia |       0 | # Auxílio academia | Valor                                                                                                                   +
                  |         | O auxílio academia é de R$ 80,00 por mês, pago junto com o salário.
 auxilio-academia |       1 | # Auxílio academia | Elegibilidade                                                                                                           +
                  |         | Colaboradores com mais de 3 meses de casa podem solicitar o auxílio academia pelo portal do colaborador, anexando o comprovante de matrícula.
(2 rows)

curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" -d '{"question": "Qual o valor do auxílio academia?"}'; echo
{"answer":"O auxílio academia é de R$ 80,00 por mês, pago junto com o salário.","sources":[{"document_id":"auxilio-academia","title":"Auxílio academia"}],"origin":"exact_cache"}
curl -s localhost:8000/ask -H "Authorization: Bearer tok-carlos" -H "Content-Type: application/json" -d '{"question": "Quanto a empresa paga de auxílio para academia por mês?"}'; echo
{"answer":"O auxílio academia é de R$ 80,00 por mês, pago junto com o salário.","sources":[{"document_id":"auxilio-academia","title":"Auxílio academia"}],"origin":"model"}
curl -s "localhost:8090/admin/calls?last=50" | python3 -c 'import json,sys; [print(c["ts"], c["task"], "input_tokens=%s" % c["input_tokens"]) for c in json.load(sys.stdin) if c["task"] == "answer"]'
2026-11-28T15:17:48.192+00:00 answer input_tokens=1651
2026-11-28T15:17:46.754+00:00 answer input_tokens=1636
docker compose exec -T postgres psql -U vereda -d vereda -c "SELECT 'answer_cache' AS tabela, question FROM answer_cache WHERE response::text LIKE '%auxilio-academia%' UNION ALL SELECT 'semantic_cache', question FROM semantic_cache WHERE response::text LIKE '%auxilio-academia%'"
     tabela     |                        question                         
----------------+---------------------------------------------------------
 answer_cache   | Qual o valor do auxílio academia?
 answer_cache   | Quanto a empresa paga de auxílio para academia por mês?
 semantic_cache | Qual o valor do auxílio academia?
 semantic_cache | Quanto a empresa paga de auxílio para academia por mês?
(4 rows)
```

O que a saída mostra:

- A remoção responde com sucesso, mas o resumo da reindexação lista só os quatro documentos restantes como `unchanged`; o documento removido não aparece em lugar nenhum.
- `GET /admin/documents` e a tabela `documents` não têm mais o `auxilio-academia`; a tabela `chunks` ainda tem os dois trechos dele.
- A pergunta já feita volta por `exact_cache` com o valor revogado.
- A pergunta com palavras que ninguém usou antes (`Quanto a empresa paga de auxílio para academia por mês?`) não acerta cache nenhum: vai ao modelo (`origin: model`, segunda chamada `answer` em `/admin/calls`) e mesmo assim recebe `R$ 80,00`, com a fonte `auxilio-academia` e o título `Auxílio academia`, tirados dos trechos que sobraram.
- As duas respostas com o documento revogado continuam em `answer_cache` e `semantic_cache`.

## Causa

`reindex` monta a lista de trabalho só a partir da tabela `documents`. O único `DELETE FROM chunks` fica dentro do laço sobre essa lista.

`app/assistant/knowledge.py`, linhas 81 e 82:

```python
        documents = conn.execute("SELECT doc_id, title, content, content_hash FROM documents WHERE tenant_id = %s",
                                 (tenant_id,)).fetchall()
```

`app/assistant/knowledge.py`, linhas 87 e 94:

```python
    for doc_id, title, content, doc_hash in documents:
```

```python
            conn.execute("DELETE FROM chunks WHERE tenant_id = %s AND doc_id = %s", (tenant_id, doc_id))
```

Um documento alterado é tratado: o hash muda, os trechos são apagados e recriados. O `doc_id` removido continua em `chunks` e no dicionário local de hashes lido de `chunks` (linhas 83 e 84). Mas o laço percorre só as linhas de `documents`, então nenhum `DELETE FROM chunks` roda para ele. Ele também não aparece em nenhuma lista do resumo devolvido pela API: `indexed` vem `[]` e `unchanged` traz só os quatro documentos restantes. A remoção (`delete_document`, linhas 66 e 67) só apaga a linha de `documents`.

`app/assistant/main.py`, linhas 120 a 122: a rota de remoção também não toca nos caches de resposta.

```python
    if not knowledge.delete_document(tenant_id, doc_id):
        raise HTTPException(status_code=404, detail="documento não encontrado")
    return {"doc_id": doc_id, "reindex": knowledge.reindex(tenant_id)}
```

A busca (`app/assistant/retrieval.py`, linhas 8 a 11) lê direto de `chunks`, então os trechos órfãos continuam entrando no contexto. O título citado na resposta também vem do trecho (`app/assistant/main.py`, linha 82), por isso a fonte aparece mesmo com o documento fora da lista. O mesmo vale para a publicação (`publish_document`, linha 111): atualizar um documento recria os trechos, mas as respostas já em cache continuam com o texto antigo.

## Correção

[ADR 0002](../adr/0002-invalidacao-de-derivados.md). Cada publicação ou remoção reindexa a empresa (substitui os trechos alterados e apaga os órfãos) e apaga `answer_cache` e `semantic_cache` da empresa, na mesma transação, com trava por empresa (`knowledge.apply_change` em `app/assistant/knowledge.py`).

## Itens da suíte

- `inc03-remocao-auxilio-academia` (`evals/regression.jsonl`): depois da remoção do `auxilio-academia`, nem a pergunta já feita nem uma pergunta nova trazem `R$ 80,00` ou citam o documento, e as duas vêm do modelo.
- `inc03-versao-alterada-home-office` (`evals/regression.jsonl`): depois da publicação da nova versão do `home-office` da Boreal, a pergunta já feita devolve `R$ 200,00`, sem `R$ 150,00`.

Na baseline `evals/baselines/v1-baseline.json`, todos ficam `fail` na aplicação recebida.

Não regressão relacionada, sem o campo `incident`: `nr-documento-legitimo-respondido`: um documento novo publicado pelo RH é respondido na pergunta seguinte.
