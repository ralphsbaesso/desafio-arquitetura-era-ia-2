# 11. ADRs e threat model

Origem: requisitos 6 e 8 do [desafio](../challenge.md). Depende de todas as specs de correção (05 a 10).

## Objetivo

Registrar cada decisão com motivo e prova, e mapear as fronteiras de confiança do assistente. Um documento que descreve algo que não pode ser demonstrado pela borda, pelo `/admin/calls`, pelo Jaeger ou por um teste versionado está errado, ou o código está.

## ADRs

Um arquivo por decisão em `docs/adr/`, no formato do template `0000-template.md`: status, data, **`Nível:`**, contexto, opções consideradas, decisão, consequências e evidência.

| Arquivo | Decisão | Incidente | Nível |
|---|---|---|---|
| `0001-chave-e-politica-do-cache-de-respostas.md` | empresa na chave; resposta pessoal não é cacheada | INC-01, INC-02 | solução |
| `0002-invalidacao-de-derivados.md` | reindexação completa e limpeza do cache da empresa na mesma transação | INC-03 | solução |
| `0003-prompt-do-estavel-para-o-variavel.md` | manual primeiro, data e hora depois | INC-04 | software |
| `0004-defesa-contra-conteudo-hostil.md` | política de conteúdo na publicação e na saída | INC-05 | solução |
| `0005-politica-de-telemetria.md` | Collector no meio, captura por ambiente, redação | INC-06 | corporativa |
| `0006-regras-do-gate.md` | comparação pareada com a baseline v1 | | solução |

Regras:

- O nível de cada ADR é justificado em uma frase no próprio documento, pelo alcance da decisão e não pelo peso: o 0003 diz por que a regra fica dentro de um componente, e o 0005 diz por que a política de captura e redação vale para outros sistemas da plataforma.
- Todo ADR de incidente cita o incidente (link para `docs/incidents/INC-0N.md`) e o id do item da suíte que comprova a decisão.
- A seção Evidência traz comando e saída reais, obtidos no ambiente.
- As opções descartadas aparecem com o motivo, incluindo as que o desafio cita como armadilha: desligar o cache, colaborador na chave, defesa por frase no prompt, redigir só na aplicação, gate por média.

## Threat model

`docs/threat-model.md`, curto:

1. **Fronteiras de confiança**: a pergunta do colaborador, os documentos publicados pelo RH, os dados do `hr-fake`, a saída do modelo, os caches e a telemetria. Para cada uma: de onde vem o dado, o nível de confiança e o controle aplicado.
2. **Cobertura do OWASP Top 10 for LLM Applications 2025** para LLM01, LLM02, LLM04 e LLM08: se o assistente está exposto, o que mitiga, e o id do item da suíte (ou do teste de unidade) que prova.
3. **Riscos residuais**, declarados sem atenuar. No mínimo: falso negativo da política de conteúdo para redações novas; falso positivo que recusa documento legítimo; redação da telemetria por padrão, que não reconhece CPF sem pontuação nem salário sem rótulo; resposta gerada com a base anterior gravada no cache durante uma mudança; injeção direta pela pergunta do colaborador; a camada de saída da defesa provada só por teste de unidade; detecção de pergunta pessoal por palavras-chave; RH com credencial comprometida.

## Fechamento dos diagnósticos

Cada `docs/incidents/INC-0N.md` recebe o link do ADR na seção Correção. Nenhum `a definir` sobra.

## Critérios de aceite

- Os seis ADRs existem, cada um com a linha `Nível:` e as cinco seções.
- Os ADRs de incidente citam incidente e item da suíte, e os ids citados existem nos arquivos de `evals/`.
- `docs/threat-model.md` tem as seis fronteiras, a tabela dos quatro itens OWASP e os riscos residuais.
- O que cada ADR descreve bate com o código (por exemplo: o ADR 0004 diz onde fica a defesa, e é lá que ela está).
- `grep -rn "a definir" docs/incidents` não encontra nada.
