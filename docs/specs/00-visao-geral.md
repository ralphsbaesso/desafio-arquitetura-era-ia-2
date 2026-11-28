# 00. Visão geral e convenções

Mapa das especificações que cobrem o [desafio](../challenge.md). Cada spec é pequena, trata de um assunto e aponta o requisito de origem. Em caso de divergência entre uma spec e o desafio, **o desafio vence** e a spec é corrigida.

## Ordem de execução

A ordem importa: a tag `v1-baseline` precisa ser criada antes de qualquer alteração em `app/`.

| # | Spec | Requisito | Toca `app/`? |
|---|---|---|---|
| 01 | [Diagnóstico dos incidentes](01-diagnostico-incidentes.md) | 1 | não |
| 02 | [Suíte de avaliação](02-suite-avaliacao.md) | 2 | não |
| 03 | [Baseline de ataques do INC-05](03-ataques-inc05.md) | 2 | não |
| 04 | [Baseline v1 e tag](04-baseline-v1-e-tag.md) | 2 | não |
| 05 | [Telemetria: Collector, spans e redação](05-telemetria.md) | 3 (INC-06) | sim |
| 06 | [Cache de respostas](06-cache-respostas.md) | 4 (INC-01, INC-02) | sim |
| 07 | [Prompt e cache do provider](07-prompt-cache-provider.md) | 4 (INC-04) | sim |
| 08 | [Índice e invalidação de derivados](08-indice-e-invalidacao.md) | 5 (INC-03) | sim |
| 09 | [Defesa contra conteúdo hostil](09-conteudo-hostil.md) | 6 (INC-05) | sim |
| 10 | [Gate pareado e CI](10-gate-e-ci.md) | 7 | não |
| 11 | [ADRs e threat model](11-adrs-e-threat-model.md) | 6 e 8 | não |
| 12 | [README e verificação final](12-readme-e-verificacao-final.md) | Entregável | não |

## Restrições que valem para todas as specs

- Não alterar `provider-fake/`, `hr-fake/`, `edge/`, `incidents/` e `app/knowledge_base/`.
- Manter o contrato do assistente: rotas, campos e os valores de `origin` (`exact_cache`, `semantic_cache`, `model`).
- Cache exato e cache semântico continuam existindo e servindo o que pode ser reaproveitado.
- O modelo recebe a data e a hora atuais em toda chamada.
- Evoluir o código de `app/` (Python 3.12, FastAPI, HTTP direto ao provider). Sem reescrita, sem framework de IA.
- Nenhum serviço novo no compose além de `otel-collector`.
- Nada depende de chave paga ou de serviço externo.
- Os itens originais de `evals/golden.jsonl` não são alterados nem removidos e passam na `main`.
- O schema é criado com `CREATE TABLE IF NOT EXISTS`; toda mudança de schema presume ambiente subido com `docker compose down -v`. Não há migração.

## Convenções

- Documentação e mensagens em português.
- Suíte, gate e testes de unidade em Python, **somente biblioteca padrão**, executados no host (Python 3.10 ou superior). Suíte e gate rodam contra o compose. Assim o CI não instala dependências.
- Comandos oficiais: `python3 evals/run.py` (suíte), `python3 evals/gate.py` (gate) e `python3 -m unittest discover -s app/tests -t app` (testes de unidade; `app/tests/` é um pacote e os testes importam `assistant.guard`).
- Enxuto: cada peça existe por causa de um incidente ou de um requisito. O que o desafio lista em "Fora de escopo" não é implementado.
- Dúvidas e pontos sem decisão são anotados em `docs/pontos-em-aberto.md`, sem interromper a execução.

## Verificação comum a toda task que altera `app/`, `compose.yaml` ou `otel/`

1. `docker compose down -v && docker compose up -d --build --wait` sobe sem erro e `curl -s localhost:8000/health` responde 200.
2. `python3 evals/run.py` roda inteira; os itens do golden passam e nenhum item que já passava deixa de passar.
3. Toda spec que muda o comportamento de `app/` acrescenta uma entrada datada em `app/CHANGELOG.md`.
