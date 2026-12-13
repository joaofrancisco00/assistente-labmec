# Avaliacao das respostas da rodada 8

Mede as 5 correcoes do laco de tentativas (da7e1fe) e a correcao do timeout de rede (a8eec31):

1. resposta vazia (ou so cerca vazia) conta como falha e gasta tentativa;
2. limite de 120 s nas tentativas com thinking;
3. entrega a MELHOR tentativa (rodou > compilou > nomes validos > menos problemas), nao a ultima;
4. aviso final tambem em falha de nome, aridade e regra semantica;
5. a frase generica "check the exact signature" saiu do prompt e da limpeza.

A wiki nao mudou desde a rodada 7, e a reserva continua sem uso para escrever nada.
Mesmo modelo (NVIDIA NIM nemotron-3.5-super), sem cache, `--executar`, mesma rubrica, mesmo avaliador.

**O que rodou e com qual codigo**

| Conjunto | Execucoes | Commit |
|---|---|---|
| Reserva (30) | 2 | a8eec31 |
| Validacao (29) + antigas (33) | 1 | da7e1fe (sem o timeout de rede, que so afeta casos travados) |

A primeira tentativa da reserva caiu na pergunta 23 com um timeout de rede: o avaliador nao tratava a excecao,
e a execucao foi descartada. Isso foi corrigido no a8eec31, que passou a registrar o erro e seguir para o proximo caso.

## Resultado

| Conjunto | r8 exec. 1 | r8 exec. 2 | **Media r8** | r7 | r6 |
|---|---:|---:|---:|---:|---:|
| **Reserva (30, inedita)** | 3.85 | 3.90 | **3.88** | 3.75 | — |
| Validacao (29) | 4.17 | — | **4.17** | 4.09 | 3.62 |
| Antigas (33) | 4.68 | — | **4.68** | 4.72 | 4.65 |

| Conjunto | Pertinencia | Correcao | Explicacao | Tamanho | Limpeza | Checks |
|---|---:|---:|---:|---:|---:|---|
| Reserva (media) | 4.75 | 3.80 | 4.33 | 4.30 | 4.28 (r7: 4.00) | 74/83 · 73/83 |
| Validacao | 4.90 | 4.14 | 4.55 | 4.34 | 4.41 (r7: 4.19) | 73/84 |
| Antigas | 4.97 | 4.73 | 4.88 | 4.48 | 4.45 (r7: 4.40) | 133/135 |

**Leitura.**

- A reserva subiu 0.13, de 3.75 para 3.88. O ganho vem quase todo da limpeza (+0.28) e de nao haver mais resposta vazia.
  A correcao tecnica subiu pouco (3.65 para 3.80): as mudancas atacaram o laco de tentativas, nao o conhecimento.
- A frase "Check the exact signature" sumiu. Em troca apareceu "I am not sure whether X...", que e o comportamento
  pedido (duvida concreta), e aparece em 15 das 122 respostas, as vezes sobre fatos triviais.
- Antigas: -0.04, dentro do ruido. A unica regressao real e gmsh_em_memoria, que nao compilou (5.0 para 3.0).
- A variacao entre execucoes continua alta: na reserva, a mesma pergunta mudou 2 ou mais pontos em
  r_neumann_significado, r_trap_abaqus, r_default_porder (pioraram) e r_diretos_comparacao, r_viga_gravidade (melhoraram).

## Os 5 itens

| Item | Rodada 7 | Rodada 8 |
|---|---|---|
| Respostas vazias | 4 em 184 | **0 em 122** |
| Respostas com mais de 5 min | 5 | 2 (ver abaixo) |
| Ultima tentativa entregue quando uma anterior era melhor | acontecia | uma tentativa anterior foi entregue em 17 casos (5 + 7 + 5 nas 3 execucoes) |
| Falha final sem aviso | 3 (nome invalido) | 0. O aviso novo apareceu em r_integral_solucao (nomes) e r_erro_link (headers) |
| "Check the exact signature" | 33 de 62 respostas | 0 |

As duas respostas lentas mostram dois furos que eu nao tinha previsto:

- **v_solucao_no_ponto, 1127 s** (antigas/validacao, da7e1fe). O limite de 120 s so era conferido quando chegava um
  pedaco do stream, e com o thinking "calado" nada chegava. O timeout de rede do a8eec31 tambem nao basta, porque o
  servidor manda keep-alive sem conteudo, o que zera o timeout de leitura. Corrigido depois da medicao (e2c2174):
  o stream do thinking agora roda numa thread com prazo de parede.
- **r_viga_gravidade, 994 s** (reserva 1). A tentativa 1, sem thinking, **degenerou**: 400 KB repetindo
  os mesmos 4 `#include` 3.700 vezes. Como as tentativas com thinking foram abandonadas, essa virou a "melhor"
  e foi entregue. Faltam um teto de tokens na geracao e um detector de repeticao.

Um efeito colateral novo: o aviso de "wrong headers or namespaces" apareceu em r_erro_link, cuja resposta tem so um
comando de shell (`g++ ... -lneopz`). E um falso positivo da checagem de includes sobre um bloco que nao e C++.

## Tempo por resposta (s)

| Conjunto | media | mediana | p90 | max | > 5 min | tentativas |
|---|---:|---:|---:|---:|---:|---:|
| Reserva r8 (60) | 68.7 | 27.4 | 152.9 | 993.8 | 1 | 1.67 |
| Reserva r7 (60) | 87.2 | 28.5 | 190.1 | 1082.1 | 3 | 1.65 |
| Validacao r8 (29) | 83.9 | 23.5 | 151.0 | 1126.9 | 1 | 1.55 |
| Validacao r7 (58) | 70.4 | 19.4 | 149.5 | 871.4 | 2 | 1.48 |
| Antigas r8 (33) | 31.1 | 22.7 | 45.1 | 90.4 | 0 | 1.15 |
| Antigas r7 (66) | 28.7 | 22.8 | 43.7 | 96.2 | 0 | 1.15 |

Na reserva 2, ja com o timeout de rede, o maximo foi 210 s e nenhuma resposta passou de 5 min.

Por tipo (reserva r8, media/mediana/p90/max): teoria 51/26/152/218, snippet 66/55/110/153, programa 144/31/160/994.

## Sugestoes para a rodada 9

1. **Busca bilingue** (ver `analise_projeto.md`): as perguntas em portugues (22%) perdem 46% dos pontos de todo o eval,
   e 7 delas chegam ao modelo com contexto vazio.
2. Teto de tokens (`max_tokens`) na geracao e um detector de repeticao: uma resposta degenerada e falha, nao
   candidata a melhor tentativa.
3. A checagem de includes so deve olhar blocos C++, nao blocos `bash`.
4. Reduzir a frase de duvida: so quando o nome nao foi validado pelo indice.
