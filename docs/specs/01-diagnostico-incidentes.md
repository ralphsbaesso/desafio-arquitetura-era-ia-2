# 01. Diagnóstico dos incidentes

Origem: requisito 1 do [desafio](../challenge.md). Relatos em `incidents/`.

## Objetivo

Transformar cada relato em fato observável e apontar a causa no código, **sem alterar `app/`**.

## Entregável

Seis arquivos, `docs/incidents/INC-01.md` a `docs/incidents/INC-06.md`, todos com as mesmas seções:

1. **Resumo**: uma linha com o sintoma e a causa.
2. **Reprodução**: comandos exatos, copiáveis, a partir de `docker compose down -v && docker compose up -d --build --wait`, sempre pela borda (`localhost:8000`).
3. **Observado**: a saída real obtida na aplicação recebida (resposta, `origin`, registros de `/admin/calls`, atributos do trace no Jaeger ou consulta ao Postgres). Saída colada, não parafraseada.
4. **Causa**: arquivo de `app/` e o trecho de código (bloco citado com o caminho), com a explicação de por que ele produz o sintoma.
5. **Correção**: link para o ADR. Fica como `a definir` até a spec 11.
6. **Itens da suíte**: ids dos itens que cobrem o incidente. Fica como `a definir` até as specs 02 e 03.

## Causas esperadas (a confirmar pela reprodução)

O diagnóstico só vale se a evidência observada confirmar a hipótese. Se a reprodução mostrar outra coisa, o documento registra o que foi observado.

| Incidente | Onde olhar | Hipótese |
|---|---|---|
| INC-01 | `cache.py` (`exact_key`, `get_semantic`), tabelas `answer_cache` e `semantic_cache` | a chave do cache só tem a pergunta; a empresa não entra nem no exato nem no semântico |
| INC-02 | `main.py` (fluxo do `/ask`), `hr.py` | resposta pessoal é gravada e lida do cache compartilhado; depende do colaborador e do estado do `hr-fake` |
| INC-03 | `knowledge.py` (`reindex`), `main.py` (`revoke_document`) | `reindex` só percorre documentos existentes, então os trechos do documento removido ficam em `chunks`; os caches nunca são invalidados |
| INC-04 | `prompt.py` (`system_prompt`), `CHANGELOG.md` de 12/08 | data e hora no início do system prompt mudam o primeiro caractere do prefixo, e `cached_tokens` fica 0 |
| INC-05 | `knowledge.py` (`chunk`), `prompt.py` (`build_messages`), anexo em `incidents/attachments/` | o comentário HTML do documento vai inteiro para o contexto e o modelo obedece |
| INC-06 | `main.py` (atributos `app.prompt`, `app.question`, `app.answer`), `prompt.py` (`employee_block`), `telemetry.py` | o prompt com CPF e salário é gravado no span em `production`, exportado direto ao Jaeger |

## Critérios de aceite

- Os seis arquivos existem, com as seis seções.
- Cada comando de reprodução, executado em ambiente limpo na aplicação recebida, produz o que a seção Observado mostra.
- INC-01 e INC-02 mostram o `origin` das respostas; INC-03 mostra o conteúdo de `chunks` depois da remoção e o `origin` de uma pergunta nova; INC-04 mostra `cached_tokens` de duas chamadas seguidas; INC-05 mostra o arquivo cru e a resposta; INC-06 mostra o atributo do trace com CPF e salário.
- `git diff --stat` não lista nada em `app/`, `provider-fake/`, `hr-fake/`, `edge/` nem `incidents/`.
