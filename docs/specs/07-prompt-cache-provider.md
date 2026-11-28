# 07. Estrutura do prompt para o cache do provider

Origem: requisito 4 do [desafio](../challenge.md), INC-04.

## Objetivo

Chamadas seguidas ao modelo reaproveitam o prefixo no cache de prompt do provider, sem perder a feature de 12/08 (data e hora atuais em toda chamada).

## Contexto

O cache do provider é por prefixo: exige pelo menos 1.024 tokens em comum, a partir do primeiro caractere, com uma chamada dos últimos 5 minutos. O manual do assistente tem cerca de 1.440 tokens e é idêntico em toda chamada, mas hoje a data e a hora vêm antes dele.

## Decisão

Ordenar o prompt do mais estável para o mais variável:

1. mensagem `system`: começa pelo manual, byte a byte igual em toda chamada, para toda empresa;
2. a data e a hora atuais vêm **depois** do manual, na mesma mensagem `system`;
3. mensagem `user`: tarefa, pergunta, empresa e contexto, como hoje.

Nada que varie por requisição, empresa ou colaborador pode aparecer antes do fim do manual. A regra fica registrada em comentário junto ao código que monta as mensagens, porque a quebra é silenciosa.

Reduzir a precisão da data e hora (por exemplo, para o minuto) não substitui a reordenação e não é feito.

## Critérios de aceite

- `POST /admin/reset` no `provider-fake`; duas perguntas diferentes que chegam ao modelo (`Qual a operadora do plano de saúde?` e `As férias coletivas são descontadas do saldo?`, com `tok-daniela`): a chamada `answer` mais recente em `/admin/calls` tem `cached_tokens >= 1024`.
- O mesmo vale quando as duas perguntas são de empresas diferentes.
- Em `development`, o trace mostra a mensagem `system` com a data e a hora atuais.
- O item `INC-04` da suíte passa; golden e demais itens continuam passando.
- `app/CHANGELOG.md` ganha a entrada da mudança.
