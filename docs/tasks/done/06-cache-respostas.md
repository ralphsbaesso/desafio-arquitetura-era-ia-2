# Task 06. Cache de respostas: empresa na chave e resposta pessoal sem cache

- Spec: [06-cache-respostas.md](../../specs/06-cache-respostas.md)
- Convenções e restrições: [00-visao-geral.md](../../specs/00-visao-geral.md)

## O que fazer

1. Adicionar `tenant_id` às tabelas de cache e às funções de `cache.py` (parâmetro obrigatório).
2. Filtrar a busca semântica pela empresa dentro da consulta.
3. Pergunta pessoal não lê nem grava nos caches.
4. Entrada no `app/CHANGELOG.md`.

## Pronto quando

- [ ] Critérios de aceite da spec conferidos pela borda em ambiente limpo.
- [ ] Itens `INC-01` e `INC-02` passam; golden e não regressão continuam passando.

Os critérios de aceite completos estão na spec. A task só vai para `done/` depois de aprovada pelo painel de QA.
