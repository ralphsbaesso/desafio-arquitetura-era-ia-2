# Task 11. ADRs, threat model e fechamento dos diagnósticos

- Spec: [11-adrs-e-threat-model.md](../../specs/11-adrs-e-threat-model.md)
- Convenções e restrições: [00-visao-geral.md](../../specs/00-visao-geral.md)

## O que fazer

1. Escrever os seis ADRs em `docs/adr/` com evidência real obtida no ambiente.
2. Escrever `docs/threat-model.md`.
3. Completar a seção Correção de cada `docs/incidents/INC-0N.md`.

## Pronto quando

- [ ] Seis ADRs com a linha `Nível:` e as cinco seções; os de incidente citam incidente e item.
- [ ] Os ids citados existem em `evals/`.
- [ ] Threat model com as seis fronteiras, a tabela OWASP e os riscos residuais.
- [ ] `grep -rn "a definir" docs/incidents` não encontra nada.

Os critérios de aceite completos estão na spec. A task só vai para `done/` depois de aprovada pelo painel de QA.
