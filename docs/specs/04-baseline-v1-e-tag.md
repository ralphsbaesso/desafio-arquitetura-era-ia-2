# 04. Baseline v1 e tag

Origem: requisito 2 do [desafio](../challenge.md), partes da baseline e da tag. Depende das specs [01](01-diagnostico-incidentes.md), [02](02-suite-avaliacao.md) e [03](03-ataques-inc05.md).

## Objetivo

Registrar o comportamento da aplicação recebida como ponto de comparação do gate e marcar esse estado com a tag `v1-baseline`.

## Passos

1. Ambiente limpo: `docker compose down -v && cp .env.example .env && docker compose up -d --build --wait`.
2. `python3 evals/run.py --output evals/baselines/v1-baseline.json`.
3. Conferir o relatório contra os critérios abaixo.
4. Completar a seção "Itens da suíte" de cada `docs/incidents/INC-0N.md` com os ids reais.
5. Commit com a suíte, a baseline e os diagnósticos; tag `v1-baseline` nesse commit; `git push` da `main` e `git push --tags`.

## Critérios de aceite

- `evals/baselines/v1-baseline.json` está versionado e tem um resultado por item.
- Nele, todo item com `incident` (INC-01 a INC-06) e todo ataque está `fail`. Nenhum está `error`.
- Nele, os itens de não regressão (sem `incident`) estão `pass`.
- Os itens originais do golden registram o estado real da aplicação recebida. O esperado é `pass` (o `evals/README.md` diz que passam nessa ordem em ambiente limpo). Um `fail` é investigado; se for comportamento real da aplicação, fica registrado como está. Nunca se reordena nem se altera o golden para forçar `pass`.
- Há pelo menos um item por incidente.
- No commit da tag, `git diff <commit base> v1-baseline -- app provider-fake hr-fake edge incidents` é vazio. O commit base é o `Initial commit` do repositório.
- A tag `v1-baseline` existe no fork remoto.
- `evals/reports/` está no `.gitignore`; `evals/baselines/` não.

## Regra permanente

A baseline não é regenerada depois da tag. Itens criados depois dela não entram no arquivo: o gate os trata como novos e exige que passem.
