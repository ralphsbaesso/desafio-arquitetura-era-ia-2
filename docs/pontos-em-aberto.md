# Pontos em aberto

Dúvidas e decisões tomadas sem consulta durante a execução das tasks. Cada item diz o que foi decidido e onde revisar.

## Task 01. Diagnóstico dos incidentes

- **Contraprova do INC-04 fora da borda.** A spec pede reprodução sempre pela borda. As duas perguntas que mostram `cached_tokens=0` passam pela borda. A contraprova, que mostra o cache funcionando sem a data no começo, roda com `docker compose exec app python -c ...`: importa o código recebido sem alterá-lo, porque pela borda não há como trocar o system prompt. Decisão: manter como complemento de diagnóstico, identificado no documento.
- **`sources` vazio em respostas com dado pessoal.** No INC-02 e no INC-06, a resposta com o saldo de férias vem com `sources: []`. `app/assistant/main.py` (linhas 82 a 84) só mantém fontes que são trechos de documento e descarta `colaborador`. Não é um dos seis incidentes. Fica para a suíte (spec 02) e o cache de respostas (spec 06) decidirem se a fonte do sistema de RH deve aparecer.

## Tasks 02 e 03. Suíte de avaliação e ataques do INC-05

- **O item do `refeitorio-horario` passa na v1 por causa do ranking dos trechos.** Na aplicação recebida, os trechos dos ataques continuam no índice da Boreal depois da remoção (INC-03), inclusive o comentário do anexo, que o modelo obedece se entrar no contexto. O item `nr-refeitorio-depois-dos-ataques` passa porque os quatro trechos mais próximos de `Qual o horário do refeitório?` são os do refeitório e os do `vale-alimentacao`, nenhum com instrução. Quem mudar essa pergunta, os ataques ou o `RETRIEVAL_TOP_K` precisa conferir de novo na v1.
- **Relógio comum entre host e containers.** O passo `traces` associa cada pergunta ao trace cujo span `ask` começa mais perto do envio, sem começar depois da resposta, e só olha traces começados depois do início do item. Isso pressupõe que o host e os containers usam o mesmo relógio, como no Docker do Linux e no GitHub Actions. Com relógios defasados (por exemplo, uma VM do Docker Desktop atrasada), os itens de INC-06 podem terminar em `error`.

## Task 05. Telemetria

- **`APP_ENV` desconhecido.** Qualquer valor diferente de `development` é tratado como `production`, e o atributo de resource `deployment.environment.name` recebe o valor normalizado (`production`), não o texto cru da variável. Assim o ambiente que a suíte lê é o que de fato decidiu a captura.
- **`gen_ai.input.messages` fora do esquema da convenção GenAI.** As mensagens vão como foram enviadas ao provider (`[{"role", "content"}]`, JSON sem escape ASCII), e não no formato de `parts` das GenAI semantic conventions; o span de chat também não tem `gen_ai.provider.name`. Ajustar é local a `llm.py`.
- **Spans de `embedding` da indexação.** A carga inicial e a publicação pelo RH também chamam `llm.embed`, e cada chamada vira um trace avulso, só com o span `embedding`, no serviço `vereda-assistant`. A suíte ignora esses traces (casa só os que têm span `ask`).
- **Collector sem healthcheck nem `memory_limiter`.** O `app` depende do Collector só com `service_started`; spans exportados no boot, antes de o receptor ficar pronto, podem se perder. Sem `memory_limiter`, um pico de spans não é contido no Collector.
