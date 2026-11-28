# Task 07. Prompt do estável para o variável (cache do provider)

- Spec: [07-prompt-cache-provider.md](../../specs/07-prompt-cache-provider.md)
- Convenções e restrições: [00-visao-geral.md](../../specs/00-visao-geral.md)

## O que fazer

1. Reordenar a mensagem `system`: manual primeiro, data e hora depois.
2. Registrar a regra em comentário junto ao código.
3. Entrada no `app/CHANGELOG.md`.

## Pronto quando

- [ ] Segunda chamada `answer` com `cached_tokens >= 1024`, inclusive entre empresas diferentes.
- [ ] Em `development`, o trace mostra a data e a hora na mensagem `system`.
- [ ] Item `INC-04` passa; demais itens continuam passando.

Os critérios de aceite completos estão na spec. A task só vai para `done/` depois de aprovada pelo painel de QA.
