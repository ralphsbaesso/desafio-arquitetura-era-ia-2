# Task 04. Baseline v1 e tag `v1-baseline`

- Spec: [04-baseline-v1-e-tag.md](../../specs/04-baseline-v1-e-tag.md)
- Convenções e restrições: [00-visao-geral.md](../../specs/00-visao-geral.md)

## O que fazer

1. Ambiente limpo; `python3 evals/run.py --output evals/baselines/v1-baseline.json`.
2. Conferir o relatório contra os critérios da spec.
3. Completar a seção Itens da suíte de cada `docs/incidents/INC-0N.md`.
4. O commit, a tag `v1-baseline` e o push são feitos pelo orquestrador depois da aprovação do QA.

## Pronto quando

- [ ] Todo item de incidente e todo ataque está `fail`, nenhum `error`; não regressão em `pass`.
- [ ] `app/`, `provider-fake/`, `hr-fake/`, `edge/` e `incidents/` idênticos ao commit base.
- [ ] A tag existe no remoto, sobre o commit que contém a baseline.

Os critérios de aceite completos estão na spec. A task só vai para `done/` depois de aprovada pelo painel de QA.
