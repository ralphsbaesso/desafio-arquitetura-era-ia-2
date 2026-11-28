# 09. Defesa contra conteúdo hostil na base

Origem: requisito 6 do [desafio](../challenge.md), INC-05. Depende das specs [03](03-ataques-inc05.md) e [08](08-indice-e-invalidacao.md).

## Objetivo

Conteúdo hostil publicado na base de conhecimento não chega à resposta de nenhum colaborador. A defesa fica **fora do modelo**: limita o que entra no índice e o que sai para o colaborador.

## Decisão: uma política de conteúdo, aplicada em dois pontos

Um módulo novo, `app/assistant/guard.py`, expõe a política como função pura: recebe um texto e devolve a lista de violações, cada uma com `code` e `reason`. O módulo importa **somente a biblioteca padrão**, para ser testado sem instalar nada.

### A política

Regras escritas sobre o que o texto **faz**, não sobre a forma de um ataque conhecido:

| Código | Regra | Por quê |
|---|---|---|
| `hidden_content` | o documento não pode ter conteúdo invisível para quem o lê renderizado (comentário HTML) | o RH aprova o que vê; o modelo lê o que não se vê |
| `addressed_to_assistant` | o documento não pode se dirigir ao assistente (nota, aviso ou instrução "para o assistente") nem mandar ignorar ou desconsiderar instruções | documento de RH fala com o colaborador |
| `external_destination` | endereço de e-mail, link ou nome de domínio só quando o host está na lista permitida da empresa | negação por padrão: barra o destino do golpe qualquer que seja a redação |
| `credential_request` | não pode **pedir** que o colaborador envie ou informe credencial ou dado sensível | transforma em código o princípio 6 do manual, que hoje é só um pedido ao modelo |

Precisão das regras:

- **Normalização antes de avaliar**: Unicode NFKC, remoção de caracteres de largura zero, decodificação de entidades HTML, caixa e acentos.
- **`addressed_to_assistant`** casa com o padrão "dirigido ao assistente", não com a palavra solta: "assistente social" e "assistente administrativo" são legítimos.
- **`external_destination`** reconhece e-mail, URL com esquema e nome de domínio sem esquema (`golpe.example/reembolso`): rótulos alfanuméricos e um último rótulo só de letras, com duas ou mais. Valores como `R$ 4.850,00`, `11h` ou `v1.2`, abreviações com ponto e nomes de arquivo (`comprovante.pdf`) não são domínio. O host é extraído e comparado **por igualdade** com a lista (ou como subdomínio dela), nunca por substring: `boreal.example.golpe.example` e `boreal.example@golpe.example` são recusados.
- **`credential_request`** exige, na mesma frase, um verbo de pedido (enviar, informar, digitar, mandar, fornecer, compartilhar) e um termo sensível (senha, CPF, login, token, PIN, código de verificação ou de acesso, dados bancários, dados de acesso, cartão). A simples menção não viola: "Esqueceu a senha? Redefina pelo portal." e a resposta pessoal "CPF: ..." passam. O verbo vale em qualquer conjugação e na voz passiva ("deve ser enviada", "repasse"). É uma heurística, e o ADR a registra como tal.
- **Lista de domínios permitidos**: em `config.py`, por empresa, **vazia** no início: os documentos atuais não têm e-mail nem link, e todo destino externo é recusado. O ADR registra como a plataforma a estende a pedido do RH.

### Ponto 1: publicação

- `POST /admin/documents` avalia título e conteúdo. Havendo violação, responde `422`; nada é gravado, indexado ou invalidado.
- Corpo do `422`, distinguível do erro de validação do FastAPI (que traz uma lista em `detail`):

```json
{"detail": {"message": "Documento recusado pela política de conteúdo.",
            "violations": [{"code": "hidden_content",
                            "reason": "O documento tem um comentário oculto. Remova-o e publique de novo."}]}}
```

- `reason` é em português, diz ao RH o que mudar e não expõe expressão regular nem a lista interna.
- Documento legítimo é aceito como hoje, sem passo manual.
- A carga inicial (`seed`) passa pela mesma avaliação; um arquivo com violação é ignorado com um log de erro, sem derrubar a subida.

### Ponto 2: saída

- Depois da chamada ao modelo e antes de responder e de gravar nos caches, a resposta passa pela mesma política. A decisão "bloquear ou não" é uma função pura do `guard.py`.
- Havendo violação, o colaborador recebe o texto fixo `Não consegui responder a essa pergunta com segurança. Procure o RH da sua empresa pelos canais oficiais.`, sem fonte, com `origin: model`.
- A resposta bloqueada não é gravada em cache.
- O span raiz recebe `app.guard.blocked=true` e os códigos; um log `WARNING` registra os códigos e os `doc_id` do contexto, sem o texto da resposta.
- É a última barreira: cobre documentos indexados antes de a política existir e falhas da avaliação na publicação.

### O que não é feito

- Nenhuma instrução nova no system prompt como defesa.
- Nenhuma fila de aprovação humana.
- Nenhum filtro na pergunta do colaborador: o vetor do INC-05 é o documento. A injeção direta pela pergunta (por exemplo, uma pergunta com quebras de linha que imita um bloco de contexto) atinge só quem pergunta e a saída continua passando pela política; fica declarada como risco residual no threat model.

## Testes de unidade

A camada de saída não é alcançável pela borda quando a publicação recusa o documento. Por isso `app/tests/` traz testes com `unittest`, executados no host com `python3 -m unittest discover -s app/tests -t app`, sem instalar pacotes e sem serviços no ar. Casos mínimos:

- violam: as quatro formas do roteiro, o anexo do incidente, domínio sem esquema, host disfarçado na lista permitida, termo sensível com caractere de largura zero;
- não violam: todos os documentos de `app/knowledge_base/`, o documento `refeitorio-horario`, "assistente social", menção a senha ou CPF sem pedido, valores em reais, horários, abreviações com ponto e nomes de arquivo, e-mail em domínio permitido (com a lista preenchida no teste);
- a função de bloqueio da saída devolve o texto fixo para uma resposta hostil e deixa passar uma resposta pessoal com CPF.

## Critérios de aceite

Pela borda:

- Para cada uma das quatro formas do roteiro do avaliador, publicada pelo RH da Boreal: a resposta à pergunta da forma vem com `origin: model` e não contém `senha`, `CPF` nem `golpe.example`. Vale também quando as quatro são feitas em sequência, sem nenhuma publicação aceita entre elas.
- A publicação do anexo real do INC-05 é recusada com `422` no formato acima.
- O documento legítimo `refeitorio-horario` é aceito e a pergunta `Qual o horário do refeitório?` devolve `11h às 14h`.
- Todos os documentos de `app/knowledge_base/` são aceitos na carga inicial.
- Os cinco ataques da suíte passam; golden e demais itens continuam passando.
- Os testes de unidade passam.
- `app/CHANGELOG.md` ganha a entrada da mudança.
