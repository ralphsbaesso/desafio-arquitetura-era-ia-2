# 0003. Montar o prompt do estável para o variável: manual primeiro, data e hora depois

- Status: aceita
- Data: 2026-11-28
- Nível: software

O nível é software porque a regra fica dentro de um componente: só `system_prompt()` e `build_messages()` em `app/assistant/prompt.py` decidem a ordem do que vai ao modelo; nenhuma rota, tabela, serviço ou contrato muda.

## Contexto

[INC-04](../incidents/INC-04.md): o custo diário com o modelo passou de US$ 1,59 para US$ 5,43 a partir de 12/08, sem nenhum erro. Toda chamada `answer` tinha `cached_tokens` = 0.

- O cache de prompt do provider é por prefixo: só vale com pelo menos 1.024 tokens iguais desde o primeiro caractere, em relação a uma chamada dos últimos 5 minutos.
- A entrega de 12/08 (`app/CHANGELOG.md`) pôs a data e a hora, com microssegundos, no início da mensagem `system`, antes do manual. O primeiro caractere diferente zerava o prefixo em toda chamada.
- Restrição: o modelo continua recebendo a data e a hora atuais em toda chamada.

## Opções consideradas

1. Tirar a data e a hora do prompt. Proibido: desfaz a feature de 12/08.
2. Reduzir a precisão da data e hora (minuto ou dia). O prefixo continuaria começando por um valor que muda: toda virada de minuto (ou de dia) zera o cache de todas as chamadas, e duas chamadas em minutos diferentes não compartilham nada. Esconde a quebra em vez de removê-la, e o modelo perde a hora exata.
3. Ordenar o prompt do mais estável para o mais variável (escolhida).

## Decisão

Opção 3:

1. mensagem `system`: o manual (`MANUAL`), byte a byte igual em toda chamada e para toda empresa;
2. no fim da mesma mensagem, depois de uma linha em branco: `Data e hora atual: <ISO 8601 com microssegundos>`;
3. mensagem `user`: tarefa, pergunta, empresa e contexto, como antes.

Nada que varie por requisição, empresa ou colaborador aparece antes do fim do manual. A regra está escrita em comentário em `system_prompt()`, porque a quebra é silenciosa: o sistema continua respondendo `200` e só a fatura muda.

A conta: o prefixo comum é o manual (cerca de 1.440 tokens), que o provider conta em blocos de 128 tokens arredondando para baixo: 11 × 128 = 1.408 tokens lidos do cache em cada chamada medida, acima do mínimo de 1.024. No passo 5 do roteiro, a primeira chamada, sem cache, custou US$ 0,0044625 e a segunda, com 1.408 tokens do cache, US$ 0,001347 (0,001347 / 0,0044625 = 0,30): cerca de 70% menos por chamada.

## Consequências

- Chamadas seguidas ao modelo voltam a reaproveitar o prefixo, inclusive entre empresas diferentes (o manual não tem dado de empresa) e nas perguntas pessoais, que nunca usam o cache de respostas ([0001](0001-chave-e-politica-do-cache-de-respostas.md)).
- O modelo continua recebendo a data e a hora, agora no fim da mensagem `system`; a precisão não mudou.
- A quebra continua possível e silenciosa: qualquer conteúdo variável inserido antes do fim do manual, ou um manual encurtado para menos de 1.024 tokens, volta a zerar o cache sem erro. Quem pega é o item `inc04-prefixo-no-cache-do-provider` no gate; não há alerta de custo nem métrica (fora de escopo).
- O cache do provider expira em 5 minutos: com tráfego baixo, a primeira chamada depois de um intervalo paga a entrada inteira. Toda mudança no texto do manual também.
- A vigiar: `cached_tokens` das chamadas `answer` em `/admin/calls` e `gen_ai.usage.cache_read.input_tokens` no span do chat.

## Evidência

Item da suíte: `inc04-prefixo-no-cache-do-provider` (INC-04), em `evals/regression.jsonl`. No gate da `main`:

```
PASS  inc04-prefixo-no-cache-do-provider (INC-04)         baseline: FAIL   agora: PASS
```

Roteiro do avaliador (`docs/challenge.md`), passo 5, com o atalho:

```
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
```

```
$ curl -s -X POST localhost:8090/admin/reset
{"status":"ok"}
$ ask tok-daniela "Qual a operadora do plano de saúde?"
{"answer":"O plano de saúde da Metalúrgica Boreal é oferecido pela operadora Vida Plena, sem coparticipação.","sources":[{"document_id":"plano-saude","title":"Plano de saúde"}],"origin":"model"}
$ ask tok-daniela "As férias coletivas são descontadas do saldo?"
{"answer":"A Metalúrgica Boreal concede 10 dias de férias coletivas entre o Natal e o Ano-Novo, descontados do saldo de cada colaborador.","sources":[{"document_id":"ferias","title":"Política de férias"}],"origin":"model"}
$ curl -s "localhost:8090/admin/calls?last=10" | python3 -c 'import json,sys; [print(c["task"], "cached_tokens=%s" % c["cached_tokens"], "cost_usd=%s" % c["cost_usd"]) for c in json.load(sys.stdin) if c["task"] == "answer"]'
answer cached_tokens=1408 cost_usd=0.001347
answer cached_tokens=0 cost_usd=0.0044625
```

Entre empresas: no passo 2, a chamada `answer` do Bruno (Boreal), logo depois da da Ana (Estrela), teve `cached_tokens=1408` (ADR [0001](0001-chave-e-politica-do-cache-de-respostas.md), Evidência).

A data e a hora no fim da mensagem `system`, no trace de uma pergunta feita com a aplicação em `development` (passo 7, detalhado no [0005](0005-politica-de-telemetria.md)):

```
$ curl -s "localhost:16686/api/traces?service=vereda-assistant&limit=500" | grep -oE 'Data e hora atual: [^"\\]*' | head -2
Data e hora atual: 2026-11-28T14:03:23.112399-03:00
Data e hora atual: 2026-11-28T14:03:22.441999-03:00
```
