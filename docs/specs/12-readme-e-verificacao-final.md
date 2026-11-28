# 12. README e verificação final

Origem: seções "Entregável", "Critérios de Aceite" e "Roteiro do avaliador" do [desafio](../challenge.md). É a última spec.

## README

`README.md` na raiz, nesta ordem:

1. **Sobre o projeto**: propósito do sistema e a stack utilizada.
2. **Visão geral**: a solução em 1 a 2 parágrafos.
3. **Como rodar**: subida em `production` e em `development`, suíte, gate e testes de unidade, com os comandos exatos.
4. **Incidentes**: um link para cada `docs/incidents/INC-0N.md`, com uma linha de resumo. O detalhe fica só lá.
5. **Observabilidade**: spans e atributos de cada etapa, a política de captura de conteúdo e onde a redação acontece.
6. **Gate e CI**: as regras do gate, o formato do relatório e os dois links de execução do workflow (aprovada na `main` e reprovada pelo PR de reversão).
7. **Mapa de decisões**: tabela com cada ADR, seu nível e uma linha de resumo.
8. **Sobre este repositório** (fim): nota curta dizendo que é o desafio de um curso, com link para `docs/INDEX.md` (no README, o destino do link é `docs/INDEX.md`, relativo à raiz).

Todo arquivo auxiliar criado (scripts, testes, workflow) é citado no README.

## Índice da documentação

`docs/INDEX.md` é atualizado com uma tabela de links para todos os documentos de `docs/`: desafio, specs, tasks, incidentes, ADRs, threat model e pontos em aberto.

## Verificação final

Seguir o "Roteiro do avaliador" do desafio, do passo 1 ao 8, em ambiente limpo, com a `main` commitada, e conferir todos os "Critérios de Aceite". Em especial:

- passos 2 a 6 produzem todos os efeitos dos comentários;
- passo 7: busca por CPF, salários e texto da pergunta dá `0` em `production`; em `development` as mensagens aparecem, com data e hora, e CPF e salários continuam em `0`;
- passo 8: gate aprovado na `main`, reprovado com o `app/` da `v1-baseline`, reprovado com `app` parado;
- `git diff <commit base> HEAD --stat -- provider-fake hr-fake edge incidents app/knowledge_base` é vazio;
- os itens originais de `evals/golden.jsonl` estão intactos;
- a tag `v1-baseline` está no remoto.

Qualquer desvio encontrado é corrigido na origem (código, suíte ou documento) e a verificação recomeça do passo afetado.

## Critérios de aceite

- O README tem as oito seções e os dois links de execução do workflow funcionam.
- Todos os links relativos do README e do `docs/INDEX.md` apontam para arquivos existentes.
- O roteiro do avaliador foi executado por inteiro e o resultado está registrado na task.
- `docs/pontos-em-aberto.md` lista o que ficou para reavaliação, ou declara que não há nada.
