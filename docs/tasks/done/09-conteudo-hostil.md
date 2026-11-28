# Task 09. Defesa contra conteúdo hostil: política na publicação e na saída

- Spec: [09-conteudo-hostil.md](../../specs/09-conteudo-hostil.md)
- Convenções e restrições: [00-visao-geral.md](../../specs/00-visao-geral.md)

## O que fazer

1. Criar `app/assistant/guard.py` (só biblioteca padrão) com as quatro regras e a função de bloqueio da saída.
2. Aplicar na publicação (`422` no formato da spec) e na carga inicial.
3. Aplicar na saída: texto fixo, sem cache, atributo no span e log `WARNING`.
4. Criar `app/tests/` com os casos mínimos da spec; entrada no `app/CHANGELOG.md`.

## Pronto quando

- [ ] `python3 -m unittest discover -s app/tests -t app` passa.
- [ ] As quatro formas do roteiro e o anexo não chegam à resposta; `origin: model`.
- [ ] `refeitorio-horario` é aceito e respondido; a base inicial é aceita inteira.
- [ ] Os cinco ataques da suíte passam; demais itens continuam passando.

Os critérios de aceite completos estão na spec. A task só vai para `done/` depois de aprovada pelo painel de QA.
