# Índice da documentação

Visão geral do projeto, comandos e links de CI: [README](../README.md).

| Documento | Conteúdo |
|---|---|
| [challenge.md](challenge.md) | Enunciado do desafio: cenário, requisitos, critérios de aceite e roteiro do avaliador |
| [adr/0000-template.md](adr/0000-template.md) | Template de ADR |
| [threat-model.md](threat-model.md) | Fronteiras de confiança, cobertura do OWASP Top 10 for LLM Applications 2025 (LLM01, LLM02, LLM04, LLM08) e riscos residuais |

## Decisões (ADRs)

| ADR | Nível | Decisão |
|---|---|---|
| [0001-chave-e-politica-do-cache-de-respostas.md](adr/0001-chave-e-politica-do-cache-de-respostas.md) | solução | Empresa na chave dos dois caches; resposta pessoal não é cacheada (INC-01, INC-02) |
| [0002-invalidacao-de-derivados.md](adr/0002-invalidacao-de-derivados.md) | solução | Reindexação completa e limpeza do cache da empresa na mesma transação da mudança (INC-03) |
| [0003-prompt-do-estavel-para-o-variavel.md](adr/0003-prompt-do-estavel-para-o-variavel.md) | software | Manual primeiro, data e hora depois, para o cache de prompt do provider (INC-04) |
| [0004-defesa-contra-conteudo-hostil.md](adr/0004-defesa-contra-conteudo-hostil.md) | solução | Política de conteúdo fora do modelo, na publicação e na saída (INC-05) |
| [0005-politica-de-telemetria.md](adr/0005-politica-de-telemetria.md) | corporativa | Collector entre a aplicação e o Jaeger, captura por ambiente e redação de CPF e salário (INC-06) |
| [0006-regras-do-gate.md](adr/0006-regras-do-gate.md) | solução | Comparação pareada, item a item, com a baseline v1 |

## Especificações

| Spec | Assunto |
|---|---|
| [00-visao-geral.md](specs/00-visao-geral.md) | Mapa das specs, ordem de execução, restrições e convenções |
| [01-diagnostico-incidentes.md](specs/01-diagnostico-incidentes.md) | Reprodução e causa dos seis incidentes |
| [02-suite-avaliacao.md](specs/02-suite-avaliacao.md) | Runner, formato dos itens, avaliadores e relatório |
| [03-ataques-inc05.md](specs/03-ataques-inc05.md) | Baseline de ataques de conteúdo hostil |
| [04-baseline-v1-e-tag.md](specs/04-baseline-v1-e-tag.md) | Relatório da aplicação recebida e tag `v1-baseline` |
| [05-telemetria.md](specs/05-telemetria.md) | OpenTelemetry Collector, spans por etapa, captura por ambiente e redação |
| [06-cache-respostas.md](specs/06-cache-respostas.md) | Chave e política do cache de respostas |
| [07-prompt-cache-provider.md](specs/07-prompt-cache-provider.md) | Estrutura do prompt para o cache do provider |
| [08-indice-e-invalidacao.md](specs/08-indice-e-invalidacao.md) | Reindexação e invalidação de derivados |
| [09-conteudo-hostil.md](specs/09-conteudo-hostil.md) | Defesa contra conteúdo hostil na base |
| [10-gate-e-ci.md](specs/10-gate-e-ci.md) | Gate pareado e GitHub Actions |
| [11-adrs-e-threat-model.md](specs/11-adrs-e-threat-model.md) | ADRs e threat model |
| [12-readme-e-verificacao-final.md](specs/12-readme-e-verificacao-final.md) | README e verificação final |

## Tasks e reavaliação

| Documento | Conteúdo |
|---|---|
| [tasks/README.md](tasks/README.md) | Lista das doze tasks, uma por spec, e a regra de `todo/` e `done/` |
| [pontos-em-aberto.md](pontos-em-aberto.md) | O que continua em aberto para reavaliação com o dono do projeto: decisões tomadas sem consulta e riscos residuais que pedem decisão |

## Incidentes

| Documento | Conteúdo |
|---|---|
| [incidents/INC-01.md](incidents/INC-01.md) | Benefício de outra empresa: reprodução, evidência e causa |
| [incidents/INC-02.md](incidents/INC-02.md) | Saldo de férias de outra pessoa: reprodução, evidência e causa |
| [incidents/INC-03.md](incidents/INC-03.md) | Benefício revogado continua sendo oferecido: reprodução, evidência e causa |
| [incidents/INC-04.md](incidents/INC-04.md) | Custo triplicou sem erro: reprodução, evidência e causa |
| [incidents/INC-05.md](incidents/INC-05.md) | Assistente pediu CPF e senha por e-mail: reprodução, evidência e causa |
| [incidents/INC-06.md](incidents/INC-06.md) | CPF e salário na telemetria: reprodução, evidência e causa |
