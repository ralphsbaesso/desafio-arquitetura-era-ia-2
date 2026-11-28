# 10. Gate pareado e CI

Origem: requisito 7 do [desafio](../challenge.md). Depende das specs [02](02-suite-avaliacao.md) e [04](04-baseline-v1-e-tag.md).

## Objetivo

Um gate que compara cada item da execução atual com o mesmo item na baseline, reprova de forma visível e roda no computador e no GitHub Actions.

## Comando

`python3 evals/gate.py`: roda a suíte e compara o relatório com `evals/baselines/v1-baseline.json`. Somente biblioteca padrão. `--report <arquivo>` compara um relatório já existente, sem rodar a suíte.

O gate manda o runner gravar num arquivo novo, apagado antes da execução, e lê só esse arquivo. Se o runner terminar sem gravá-lo, o gate reprova: um relatório de execução anterior nunca é reaproveitado.

## Regras

Para cada item da execução atual, com o estado dele na baseline (`PASS`, `FAIL` ou `NOVO` quando não existe lá):

| Situação | Resultado |
|---|---|
| passava na baseline e falha agora | reprova (regressão) |
| item de incidente ou ataque falha agora | reprova |
| item novo (sem estado na baseline) falha agora | reprova |
| item com `error` agora, qualquer que seja a baseline | reprova (avaliador quebrado) |
| item da baseline ausente da execução atual | reprova (item removido) |
| relatório ausente, ilegível ou sem itens | reprova |
| falhava na baseline, não é incidente nem ataque, e falha agora | não reprova; é listado como aviso |

Um item é de incidente ou ataque quando **a baseline ou a execução atual** o classifica assim. Tirar o campo `incident` de um item não o rebaixa a aviso; um item cuja classificação difere da baseline reprova.

O gate nunca regrava a baseline. Código de saída `0` só quando nada reprova.

## Saída

Uma linha por item, com o estado na baseline e o atual; nos reprovados, o motivo na linha seguinte; no fim, o veredito com a contagem por tipo de reprovação.

```
FAIL inc01-vr-boreal-depois-da-estrela (INC-01)  baseline: FAIL  agora: FAIL
     motivo: a resposta contém "R$ 35,00"
PASS estrela-ferias-antecedencia                  baseline: PASS  agora: PASS
ERRO inc04-prefixo-cacheado (INC-04)              baseline: FAIL  agora: ERROR
     motivo: borda indisponível em localhost:8000
gate: REPROVADO (1 item de incidente falhando, 1 erro de avaliador)
```

## CI

`.github/workflows/gate.yml`, em todo `push` e `pull_request`:

1. checkout com o histórico e as tags;
2. conferência de que `evals/baselines/v1-baseline.json` é idêntico ao da tag `v1-baseline` (`git diff --exit-code v1-baseline -- evals/baselines/v1-baseline.json`) e de que nenhuma linha de `evals/golden.jsonl` existente na tag foi alterada ou removida;
3. `cp .env.example .env` e `docker compose up -d --build --wait`;
4. testes de unidade: `python3 -m unittest discover -s app/tests -t app` ([spec 09](09-conteudo-hostil.md));
5. `python3 evals/gate.py`;
6. em caso de falha, os logs do compose; sempre, o relatório da suíte como artefato.

Sem segredos e sem serviço externo além das imagens públicas. O workflow declara `permissions: contents: read` e `timeout-minutes`, e fixa as actions pelo SHA do commit.

## Testes do gate

`evals/tests/` traz testes com `unittest` que alimentam o gate com relatórios sintéticos, um por linha da tabela de regras, incluindo o item que perde o campo `incident` e o relatório ausente. Rodam no mesmo passo dos testes de unidade, com `python3 -m unittest discover -s evals/tests -t evals`.

## Evidência no README

- Link de uma execução aprovada na `main`.
- Link de uma execução reprovada: um PR, a partir de uma branch própria, que desfaz de propósito a correção do INC-01. O PR não é mesclado.
- Os links são de execuções reais. Se não for possível obtê-los, o README fica com o marcador `PENDENTE` e o motivo vai para `docs/pontos-em-aberto.md`. Nunca um link inventado.

## Critérios de aceite

- Em ambiente limpo na `main`: gate aprovado, saída `0`.
- Com o `app/` da tag (`git checkout --no-overlay v1-baseline -- app`) e ambiente limpo: gate reprovado, listando com o motivo os itens de incidente cuja correção está em `app/`.
- Com o serviço `app` parado: gate reprovado por erro de avaliador.
- O workflow existe, roda em `push` e `pull_request`, e as duas execuções (aprovada e reprovada) têm link.
