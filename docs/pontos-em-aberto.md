# Pontos em aberto

Dúvidas e decisões tomadas sem consulta durante a execução das tasks. Cada item diz o que foi decidido e onde revisar.

## Task 01. Diagnóstico dos incidentes

- **Contraprova do INC-04 fora da borda.** A spec pede reprodução sempre pela borda. As duas perguntas que mostram `cached_tokens=0` passam pela borda. A contraprova, que mostra o cache funcionando sem a data no começo, roda com `docker compose exec app python -c ...`: importa o código recebido sem alterá-lo, porque pela borda não há como trocar o system prompt. Decisão: manter como complemento de diagnóstico, identificado no documento.
- **`sources` vazio em respostas com dado pessoal.** No INC-02 e no INC-06, a resposta com o saldo de férias vem com `sources: []`. `app/assistant/main.py` (linhas 82 a 84) só mantém fontes que são trechos de documento e descarta `colaborador`. Não é um dos seis incidentes. Fica para a suíte (spec 02) e o cache de respostas (spec 06) decidirem se a fonte do sistema de RH deve aparecer.
