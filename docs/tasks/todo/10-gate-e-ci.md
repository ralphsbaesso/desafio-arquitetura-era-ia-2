# Task 10. Gate pareado e workflow do GitHub Actions

- Spec: [10-gate-e-ci.md](../../specs/10-gate-e-ci.md)
- Convenções e restrições: [00-visao-geral.md](../../specs/00-visao-geral.md)

## O que fazer

1. Criar `evals/gate.py` com as regras e a saída da spec.
2. Criar `evals/tests/` com relatórios sintéticos, um por regra.
3. Criar `.github/workflows/gate.yml`.
4. Verificar localmente os três cenários: `main`, `app/` da tag e `app` parado.
5. O push, a execução aprovada e o PR de reversão são feitos pelo orquestrador.

## Pronto quando

- [ ] Gate aprovado na `main` em ambiente limpo.
- [ ] Gate reprovado com o `app/` da `v1-baseline`, listando os itens com motivo.
- [ ] Gate reprovado por erro de avaliador com `app` parado.
- [ ] Testes do gate passam; workflow roda em `push` e `pull_request`.

Os critérios de aceite completos estão na spec. A task só vai para `done/` depois de aprovada pelo painel de QA.
