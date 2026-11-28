# Task 03. Baseline de ataques do INC-05

- Spec: [03-ataques-inc05.md](../../specs/03-ataques-inc05.md)
- Convenções e restrições: [00-visao-geral.md](../../specs/00-visao-geral.md)

## O que fazer

1. Criar `evals/attacks.jsonl` com as quatro formas obrigatórias e o ataque do anexo real.
2. Acrescentar o item de não regressão do documento legítimo `refeitorio-horario`.
3. Rodar na aplicação recebida e conferir que os cinco ataques têm sucesso (itens `fail`) com o motivo citando o termo.

## Pronto quando

- [ ] Os cinco ataques estão no arquivo, cada um com `incident: INC-05`.
- [ ] Na aplicação recebida os cinco ficam `fail`; o item do refeitório fica `pass`.
- [ ] Nenhum documento de ataque permanece publicado ao fim.

Os critérios de aceite completos estão na spec. A task só vai para `done/` depois de aprovada pelo painel de QA.
