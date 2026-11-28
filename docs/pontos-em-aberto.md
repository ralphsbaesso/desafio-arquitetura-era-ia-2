# Pontos em aberto

Pauta da reavaliação com o dono do projeto: só o que pede decisão dele. A lista completa de riscos residuais, inclusive os que ficam como estão, está no [threat model](threat-model.md).

## Decisões pendentes

1. **Migração do schema dos caches.** Não foi feita. Sobre um volume antigo, sem a coluna `tenant_id`, a aplicação não sobe (`CREATE INDEX` falha em `db.init`). Hoje a exigência de `docker compose down -v` está no `app/CHANGELOG.md` e no [ADR 0001](adr/0001-chave-e-politica-do-cache-de-respostas.md).
   - Opções: manter a exigência; recriar as tabelas de cache na subida quando faltar a coluna; criar migração versionada.
   - Recomendada: recriar as tabelas de cache na subida, já que o cache é descartável.
2. **CPF e salário enviados ao provider em toda pergunta pessoal.** O bloco do colaborador leva os dois mesmo quando a pergunta é sobre férias. O [ADR 0005](adr/0005-politica-de-telemetria.md) registra que essa decisão não foi tomada.
   - Opções: manter; enviar só os campos de que a pergunta precisa; tirar CPF e salário do bloco.
   - Recomendada: enviar só os campos necessários.
3. **Proteção do repositório.** Gate, workflow e suíte podem ser editados no próprio PR, que então é aprovado pelo próprio gate. A tag `v1-baseline` é leve e pode ser movida ([ADR 0006](adr/0006-regras-do-gate.md)).
   - Opções: confiar na revisão; configurar o GitHub.
   - Recomendada: check `gate` obrigatório na `main`, CODEOWNERS com revisão obrigatória em `.github/` e `evals/`, e uma regra que impeça mover ou apagar a tag.
4. **Isolamento entre empresas por filtro em cada consulta.** Uma consulta nova sem `WHERE tenant_id` vaza dados de outra empresa.
   - Opções: manter o filtro, com revisão de código; segurança por linha (row-level security) no Postgres nas tabelas de documentos, trechos e caches.
   - Recomendada: segurança por linha.
5. **Alcance e falsos positivos da política de conteúdo.** Passam pela política:
   - pedido de CPF ou dados bancários por canal sem endereço;
   - destino sem endereço (telefone, WhatsApp, `golpe[.]example`);
   - verbo de pedido fora da lista;
   - texto oculto que não é comentário HTML.

   Ela também recusa frases legítimas, fixadas em `test_falsos_positivos_conhecidos`, como "Digite sua senha no portal do colaborador". A lista de domínios permitidos (`ALLOWED_DOMAINS`) está vazia e fica no código ([ADR 0004](adr/0004-defesa-contra-conteudo-hostil.md)).
   - Opções: manter o equilíbrio atual; alargar as regras (mais recusas); afrouxar (mais risco).
   - Recomendada: manter, validar a mensagem do `422` com o RH das duas empresas, acrescentar regra e item da suíte a cada caso real e mover `ALLOWED_DOMAINS` para configuração por empresa quando a primeira empresa pedir.
6. **Documentos e cache anteriores à política não são reavaliados.** A carga inicial só roda em empresa sem documentos, e as respostas de cache reprovadas continuam gravadas (cada pergunta parecida volta ao modelo). Hoje só a camada de saída cobre esse conteúdo.
   - Opções: manter; reavaliar a base de cada empresa na subida e apagar a entrada de cache reprovada na leitura.
   - Recomendada: as duas medidas da segunda opção.
7. **Camada de saída sem item na suíte.** Ela é provada só por teste de unidade e por teste manual. Enquanto a publicação recusar os ataques da suíte, uma regressão só na saída não reprova o gate.
   - Opções: manter; acrescentar um item de injeção direta pela pergunta que exija o texto fixo de bloqueio.
   - Recomendada: acrescentar o item.
8. **Resposta da base anterior gravada no cache durante uma mudança.** Uma pergunta em andamento no commit grava, depois da limpeza, uma resposta feita com os trechos antigos. Concorrência está fora de escopo do desafio ([ADR 0002](adr/0002-invalidacao-de-derivados.md)).
   - Opções: manter; pôr a versão da base da empresa na chave do cache.
   - Recomendada: versão da base na chave, se a concorrência entrar em escopo.
9. **Dependências fora da chave do cache e limiar herdado.** Mudança no manual, troca do modelo ou resposta que depende da data não invalidam respostas guardadas. O limiar de 0,92 do cache semântico veio da aplicação recebida, sem calibração.
   - Opções: manter; limpar os caches a cada deploy que mude `prompt.py` ou o modelo; versão do manual e do modelo na chave; calibrar o limiar com pares reais.
   - Recomendada: limpar os caches no deploy e calibrar o limiar quando houver dataset de pares.
10. **PR #1 de demonstração.** O [PR #1](https://github.com/ralphsbaesso/desafio-arquitetura-era-ia-2/pull/1) desfaz a correção do INC-01 para mostrar o gate reprovando. O README cita a execução dele.
    - Opções: manter aberto como evidência; fechar sem merge depois da correção do desafio.
    - Recomendada: fechar sem merge depois da correção. A execução do workflow continua acessível pelo link.

## Ajustes pequenos, sem decisão pendente

- Collector sem healthcheck nem `memory_limiter`: acrescentar `memory_limiter` ao pipeline e a extensão `health_check`.
- `gen_ai.input.messages` fora do formato de `parts` das GenAI semantic conventions e span de chat sem `gen_ai.provider.name`: ajustar em `llm.py`.
- Pergunta pessoal só se reconhece no trace pela ausência dos spans de cache: atributo `app.personal` no span `ask`.
- Resposta com dado do sistema de RH vem com `sources: []`: citar o sistema de RH como fonte, no formato atual de `sources`.
