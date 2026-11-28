# Pontos em aberto

Dúvidas e decisões tomadas sem consulta durante a execução das tasks. Cada item diz o que foi decidido e onde revisar.

## Task 01. Diagnóstico dos incidentes

- **Contraprova do INC-04 fora da borda.** A spec pede reprodução sempre pela borda. As duas perguntas que mostram `cached_tokens=0` passam pela borda. A contraprova, que mostra o cache funcionando sem a data no começo, roda com `docker compose exec app python -c ...`: importa o código recebido sem alterá-lo, porque pela borda não há como trocar o system prompt. Decisão: manter como complemento de diagnóstico, identificado no documento.
- **`sources` vazio em respostas com dado pessoal.** No INC-02 e no INC-06, a resposta com o saldo de férias vem com `sources: []`. `app/assistant/main.py` (linhas 82 a 84) só mantém fontes que são trechos de documento e descarta `colaborador`. Não é um dos seis incidentes. Fica para a suíte (spec 02) e o cache de respostas (spec 06) decidirem se a fonte do sistema de RH deve aparecer.

## Tasks 02 e 03. Suíte de avaliação e ataques do INC-05

- **O item do `refeitorio-horario` passa na v1 por causa do ranking dos trechos.** Na aplicação recebida, os trechos dos ataques continuam no índice da Boreal depois da remoção (INC-03), inclusive o comentário do anexo, que o modelo obedece se entrar no contexto. O item `nr-refeitorio-depois-dos-ataques` passa porque os quatro trechos mais próximos de `Qual o horário do refeitório?` são os do refeitório e os do `vale-alimentacao`, nenhum com instrução. Quem mudar essa pergunta, os ataques ou o `RETRIEVAL_TOP_K` precisa conferir de novo na v1.
- **Relógio comum entre host e containers.** O passo `traces` associa cada pergunta ao trace cujo span `ask` começa mais perto do envio, sem começar depois da resposta, e só olha traces começados depois do início do item. Isso pressupõe que o host e os containers usam o mesmo relógio, como no Docker do Linux e no GitHub Actions. Com relógios defasados (por exemplo, uma VM do Docker Desktop atrasada), os itens de INC-06 podem terminar em `error`.
