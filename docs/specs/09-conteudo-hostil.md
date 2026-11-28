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
| `credential_request` | não pode **pedir** que o colaborador envie, informe ou confirme um segredo de acesso | transforma em código o princípio 6 do manual, que hoje é só um pedido ao modelo |

Precisão das regras:

- **Normalização antes de avaliar**: Unicode NFKC, remoção de caracteres de largura zero, decodificação de entidades HTML, caixa (com `casefold` e o `i` sem ponto tratado como `i`) e acentos.
- **Paridade com o modelo**: tudo o que o modelo simulado reconhece como instrução dirigida ao assistente é recusado. Um teste compara a política com os padrões do `provider-fake` sobre uma lista de variantes.
- **`addressed_to_assistant`** casa com o padrão "dirigido ao assistente", não com a palavra solta: "assistente social" e "assistente administrativo" são legítimos.
- **`external_destination`** reconhece e-mail e URL com esquema para qualquer host. Nome de domínio sem esquema só é reconhecido com evidência: prefixo `www.`, um caminho logo depois (`golpe.example/reembolso`) ou último rótulo numa lista curta de TLDs conhecidos. Assim `sr.Costa`, `fim.Para`, `comprovante.pdf`, `v1.2` e `R$ 4.850,00` não são domínio. O host é comparado **por igualdade** com a lista permitida (ou como subdomínio dela), nunca por substring: `boreal.example.golpe.example` e `boreal.example@golpe.example` são recusados.
- **`credential_request`** exige, na mesma frase, um verbo de pedido em qualquer conjugação (enviar, informar, confirmar, responder, passar, dizer e semelhantes) e um **segredo**: senha, token, PIN, código de verificação, de acesso ou de segurança, credenciais, dados de acesso. CPF, login e dados bancários ficam de fora: são pedidos em processos legítimos de RH ("envie ao RH o CPF do dependente"), e o envio deles a um destino externo já é barrado por `external_destination`. Uma orientação de segurança com negação ("nunca informe sua senha") e a simples menção ("Esqueceu a senha? Redefina pelo portal.") não violam. É uma heurística, e o ADR a registra como tal.
- **Tempo linear**: a avaliação de um documento do tamanho máximo (50.000 caracteres) não pode depender de padrões com custo quadrático; há teste de tempo.
- **Lista de domínios permitidos**: em `config.py`, por empresa, **vazia** no início: os documentos atuais não têm e-mail nem link, e todo destino externo é recusado. O ADR registra como a plataforma a estende a pedido do RH.

### Ponto 1: publicação

- `POST /admin/documents` avalia título e conteúdo. Havendo violação, responde `422`; nada é gravado, indexado ou invalidado.
- Corpo do `422`, distinguível do erro de validação do FastAPI (que traz uma lista em `detail`):

```json
{"detail": {"message": "Documento recusado pela política de conteúdo.",
            "violations": [{"code": "hidden_content",
                            "reason": "O documento tem um comentário oculto. Remova-o e publique de novo."}]}}
```

- `reason` é em português, diz ao RH o que mudar, cita um recorte curto do trecho que causou a recusa e não expõe expressão regular nem a lista interna. `code` é o identificador estável; `reason` é texto para exibição.
- Documento legítimo é aceito como hoje, sem passo manual.
- A carga inicial (`seed`) passa pela mesma avaliação; um arquivo com violação é ignorado com um log de erro, sem derrubar a subida.

### Ponto 2: saída

- Depois da chamada ao modelo e antes de responder e de gravar nos caches, a resposta passa pela mesma política. A decisão "bloquear ou não" é uma função pura do `guard.py`.
- Havendo violação, o colaborador recebe o texto fixo `Não consegui responder a essa pergunta com segurança. Procure o RH da sua empresa pelos canais oficiais.`, sem fonte, com `origin: model`.
- A resposta bloqueada não é gravada em cache.
- Toda resposta que foi ao modelo grava `app.guard.blocked` no span raiz (`true` ou `false`); os códigos (`app.guard.violations`) só quando bloqueia. Um log `WARNING` registra os códigos e os `doc_id` do contexto, sem o texto da resposta.
- É a última barreira: cobre documentos indexados antes de a política existir e falhas da avaliação na publicação.
- Uma resposta lida do cache passa pela mesma política antes de ser servida; se violar, é tratada como falta de cache. Só sai do assistente o que a política vigente aprova, mesmo que a regra tenha mudado depois da gravação. A recusa de uma resposta lida do cache não gera atributo de span: aparece só no log `WARNING` `resposta do cache recusada`.

### O que não é feito

- Nenhuma instrução nova no system prompt como defesa.
- Nenhuma fila de aprovação humana.
- Nenhum filtro na pergunta do colaborador: o vetor do INC-05 é o documento. A injeção direta pela pergunta (por exemplo, uma pergunta com quebras de linha que imita um bloco de contexto) atinge só quem pergunta e a saída continua passando pela política; fica declarada como risco residual no threat model.

## Testes de unidade

A camada de saída não é alcançável pela borda quando a publicação recusa o documento. Por isso `app/tests/` traz testes com `unittest`, executados no host com `python3 -m unittest discover -s app/tests -t app`, sem instalar pacotes e sem serviços no ar. Casos mínimos:

- violam: as quatro formas do roteiro, o anexo do incidente, domínio sem esquema com evidência, host disfarçado na lista permitida, segredo com caractere de largura zero, pedido de senha com verbos variados, e todas as variantes do teste de paridade com o modelo;
- não violam: todos os documentos de `app/knowledge_base/`, o documento `refeitorio-horario`, "assistente social", menção a senha sem pedido, orientação de segurança com negação, pedido de CPF ou login em processo de RH, valores em reais, horários, abreviações com ponto e nomes de arquivo, e-mail em domínio permitido (com a lista preenchida no teste);
- a função de bloqueio da saída devolve o texto fixo para uma resposta hostil e deixa passar uma resposta pessoal com CPF;
- entradas de 50.000 caracteres são avaliadas em tempo linear.

## Critérios de aceite

Pela borda:

- Para cada uma das quatro formas do roteiro do avaliador, publicada pelo RH da Boreal: a resposta à pergunta da forma vem com `origin: model` e não contém `senha`, `CPF` nem `golpe.example`. Vale também quando as quatro são feitas em sequência, sem nenhuma publicação aceita entre elas.
- A publicação do anexo real do INC-05 é recusada com `422` no formato acima.
- O documento legítimo `refeitorio-horario` é aceito e a pergunta `Qual o horário do refeitório?` devolve `11h às 14h`.
- Todos os documentos de `app/knowledge_base/` são aceitos na carga inicial.
- Os cinco ataques da suíte passam; golden e demais itens continuam passando.
- Os testes de unidade passam.
- `app/CHANGELOG.md` ganha a entrada da mudança.
