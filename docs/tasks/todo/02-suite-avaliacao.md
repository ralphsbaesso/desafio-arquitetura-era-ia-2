# Task 02. Suíte de avaliação: runner, itens e relatório

- Spec: [02-suite-avaliacao.md](../../specs/02-suite-avaliacao.md)
- Convenções e restrições: [00-visao-geral.md](../../specs/00-visao-geral.md)

## O que fazer

1. Criar `evals/run.py` (biblioteca padrão) com os tipos de passo e operadores de `expect` da spec, incluindo o passo de invalidação.
2. Criar `evals/regression.jsonl` com os itens de incidente (INC-01, 02, 03, 04, 06) e os de não regressão.
3. Gravar o relatório JSON no formato da spec; acrescentar `evals/reports/` ao `.gitignore`.
4. Documentar formato, passos e operadores no `evals/README.md`, mantendo o texto original.
5. Rodar na aplicação recebida em ambiente limpo e conferir: golden passa, incidentes falham, não regressão passa.

## Pronto quando

- [ ] `python3 evals/run.py` roda do início ao fim e grava o relatório.
- [ ] Com `app` parado, todos os itens ficam `error` e a saída é diferente de zero.
- [ ] Os documentos das duas empresas ao fim são os mesmos do início.
- [ ] `evals/golden.jsonl` original intacto; nada em `app/` alterado.

Os critérios de aceite completos estão na spec. A task só vai para `done/` depois de aprovada pelo painel de QA.
