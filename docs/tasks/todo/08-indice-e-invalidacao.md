# Task 08. Reindexação completa e invalidação do cache da empresa

- Spec: [08-indice-e-invalidacao.md](../../specs/08-indice-e-invalidacao.md)
- Convenções e restrições: [00-visao-geral.md](../../specs/00-visao-geral.md)

## O que fazer

1. Fazer a reindexação refletir o estado atual: remover trechos de documentos removidos.
2. Apagar o cache da empresa quando a base muda; nada muda quando o documento é idêntico.
3. Uma transação explícita por mudança, com trava por empresa; embeddings calculados antes.
4. Usar o mesmo caminho na carga inicial; entrada no `app/CHANGELOG.md`.

## Pronto quando

- [ ] Critérios de aceite da spec conferidos pela borda e no Postgres.
- [ ] Item `INC-03` passa; demais itens continuam passando.
- [ ] A suíte pode ser reexecutada sem `down -v`.

Os critérios de aceite completos estão na spec. A task só vai para `done/` depois de aprovada pelo painel de QA.
