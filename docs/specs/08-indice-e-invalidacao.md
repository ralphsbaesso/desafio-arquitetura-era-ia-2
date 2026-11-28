# 08. Índice e invalidação de derivados

Origem: requisito 5 do [desafio](../challenge.md), INC-03. Depende da [spec 06](06-cache-respostas.md).

## Objetivo

Quando a base de uma empresa muda, tudo o que foi derivado dela muda junto: os trechos indexados e as respostas guardadas nos dois caches.

## Decisões

### Reindexação reflete o estado atual dos documentos

Depois de qualquer publicação ou remoção, `chunks` da empresa contém exatamente os trechos dos documentos existentes:

- documento novo ou alterado: os trechos antigos são substituídos pelos novos;
- documento removido: seus trechos são apagados;
- documento sem mudança: pulado, como hoje;
- idempotente: rodar duas vezes seguidas não muda nada.

O resumo devolvido ganha a lista `removed` (campo aditivo; o contrato não muda).

### Mudou a base, o cache da empresa é apagado

- Toda publicação ou remoção que altera a base apaga as entradas de `answer_cache` e `semantic_cache` da empresa.
- A invalidação é por empresa inteira, não por documento citado: uma resposta "não encontrei" não cita documento nenhum e também fica errada quando um documento novo passa a responder a pergunta.
- Publicar um documento idêntico ao já publicado (mesmo `content_hash`) não muda a base e não invalida nada.
- O cache da outra empresa não é tocado.

### Uma transação por mudança

Os embeddings dos documentos alterados são calculados antes. Depois, numa única transação explícita (as conexões de `db.connect()` são `autocommit`): gravação ou remoção do documento, troca dos trechos, remoção dos trechos órfãos e limpeza do cache da empresa. A transação começa travando a empresa (`pg_advisory_xact_lock` sobre o `tenant_id`) e lê a lista de documentos já dentro dela, para que duas publicações simultâneas não apaguem os trechos uma da outra. Se o cálculo dos embeddings falhar, nada é gravado: o documento não some da lista deixando trechos e cache para trás.

A carga inicial (`seed`) usa o mesmo caminho.

### Risco residual declarado

Uma pergunta em andamento no instante da mudança pode gravar no cache, depois da limpeza, uma resposta gerada com a base anterior. O desafio põe concorrência fora de escopo; o risco é registrado no ADR 0002 com a alternativa (versão da base na chave do cache) e o motivo de não adotá-la agora.

## Critérios de aceite

Pela borda, em ambiente limpo:

- `tok-ana` pergunta `Qual o valor do auxílio academia?` e recebe `R$ 80,00`. O RH da Estrela remove `auxilio-academia`. `tok-carlos` faz a mesma pergunta e `tok-ana` pergunta `Como funciona o auxílio academia da empresa?`: nenhuma das respostas contém `R$ 80,00` nem cita o documento.
- `tok-bruno` pergunta `Qual o valor do auxílio home office?` e recebe `R$ 150,00`. O RH da Boreal publica a nova versão do `home-office`. `tok-daniela` faz a mesma pergunta e recebe `R$ 200,00`, sem `R$ 150,00`.
- Depois da remoção, `SELECT COUNT(*) FROM chunks WHERE doc_id = 'auxilio-academia'` devolve `0`.
- Uma mudança na base da Boreal não tira do cache uma resposta da Estrela.
- O item `INC-03` da suíte passa; golden e demais itens continuam passando.
- `app/CHANGELOG.md` ganha a entrada da mudança.
