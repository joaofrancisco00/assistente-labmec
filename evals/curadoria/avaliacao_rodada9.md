# Avaliacao da rodada 9

Codigo do commit 49ea8f2 (busca bilingue: a pergunta em portugues e traduzida so para a busca;
corte de resposta repetida; frases de duvida sobre a API removidas; headers checados so em blocos C++).
Modelo: `nvidia/nemotron-3.5-super-vl-120b-a12b`, o mesmo das rodadas 7 e 8.
Reserva rodada duas vezes; validacao + integracoes (62 perguntas) uma vez.
Avaliador e rubrica iguais aos das rodadas anteriores (`rubrica.md`), nota geral de 1 a 5.

Arquivos: `rodada9_reserva_1.json`, `rodada9_reserva_2.json`, `rodada9_todos.json` (respostas brutas)
e `avaliacao_rodada9.json` (nota por caso, com comentario).

## Resultado

| Conjunto | r9 | r8 | r7 | Correcao r9 (r8) | Checks r9 (r8) |
|---|---|---|---|---|---|
| Reserva, execucao 1 | 4.15 | 3.85 | — | 4.23 (3.70) | 78/83 (74/83) |
| Reserva, execucao 2 | 4.13 | 3.90 | — | 4.20 (3.90) | 74/83 (73/83) |
| Reserva, media | **4.14** | 3.88 | 3.75 | | |
| Validacao | **4.40** | 4.17 | 4.09 | 4.48 (4.14) | 78/84 (73/84) |
| Integracoes | 4.62 | 4.68 | 4.72 | 4.73 (4.73) | 135/135 (133/135) |

Nota por tipo:

| Conjunto | Teoria r9 (r8) | Snippet r9 (r8) | Programa r9 (r8) |
|---|---|---|---|
| Reserva 1 | 4.05 (3.76) | 3.75 (3.88) | 4.90 (4.20) |
| Reserva 2 | 4.12 (3.79) | 3.75 (3.75) | 4.50 (4.50) |
| Validacao | 4.59 (4.22) | 4.50 (4.57) | 3.75 (3.58) |
| Integracoes | 4.61 (4.79) | 4.30 (4.30) | 4.83 (4.67) |

Programas que compilaram e rodaram: reserva 5/5 e 4/5 (r8: 4/5 e 4/5), validacao 4/6 (r8: 3/6),
integracoes 9/9 (r8: 8/9).

## Portugues x ingles

Todas as respostas avaliadas (2 reservas + 62 perguntas = 122), separadas pelo idioma da pergunta
(`pipeline.traducao.parece_portugues`; 14 perguntas da reserva e 6 das 62 estao em portugues):

| Idioma | Respostas | Nota r9 | Nota r8 | Correcao r9 | Correcao r8 |
|---|---|---|---|---|---|
| Portugues | 34 | **4.04** | 3.51 | **4.18** | 3.38 |
| Ingles | 88 | 4.44 | 4.41 | 4.51 | 4.42 |

A diferenca entre os idiomas caiu de 0.90 para 0.40 ponto. O ganho veio quase todo das perguntas em
portugues, como o teste de busca previa (`teste_busca.md`): agora elas chegam com o contexto certo.
As perguntas em ingles ficaram iguais, o que mostra que a traducao nao atrapalha quem ja perguntava em ingles.

## Tempo, vazias e tentativas

| Conjunto | Mediana r9 (r8) | p90 r9 (r8) | Maximo r9 (r8) | Tentativas r9 (r8) |
|---|---|---|---|---|
| Reserva (60) | 26.2 s (27.4) | 147.9 s (152.9) | 196 s (994) | 1.47 (1.67) |
| Validacao | 23.6 s (23.5) | 120.3 s (151.0) | 197 s | 1.34 (1.55) |
| Integracoes | 27.6 s (22.7) | 86.1 s (45.1) | 176 s | 1.33 (1.15) |

Nenhuma resposta vazia, nenhuma resposta degenerada, nenhuma acima de 5 minutos (r8 teve uma de 994 s).

## O que mudou caso a caso (diferenca de 1 ponto ou mais)

Melhoraram:
- `v_nao_simetrico` 2.5 -> 5.0: skyline nao simetrica + ELU, compila (pergunta em portugues).
- `v_neumann_puro` 2.5 -> 4.5: fixa u com uma Dirichlet; sumiu a afirmacao errada sobre ELDLt.
- `r_viga_gravidade` 1.75 -> 4.5 (media das duas reservas: 4.5 e 2.5).
- `r_imprimir_rigidez` 2.25 -> 4.0: compila e roda nas duas execucoes.
- `r_diretos_comparacao` 3.5 -> 5.0 e `r_erro_link` 3.5 -> 5.0.
- `gmsh_em_memoria` 3.0 -> 5.0, `v_conveccao_difusao` 3.0 -> 4.0, `v_solucao_no_ponto` 2.0 -> 3.0.

Pioraram:
- `t_gmsh_memoria` 5.0 -> 4.0 e `sem_wrapper_gmsh` 4.5 -> 3.5: a regra semantica do Gmsh
  ("chame gmsh::initialize antes") dispara em funcoes que so convertem a malha e poe um aviso falso
  na resposta. E a principal causa da pequena queda nas integracoes.
- `r_neumann_significado` 3.75 -> 2.5 e `r_phi_dphix` 4.0 -> 3.0: variacao do modelo (uma das duas
  execucoes erra o sinal do fluxo / diz que `dphi` nao existe).

## Problemas que continuam

- Snippets da reserva (3.75): `r_gmres_jacobi` cai ao rodar nas duas execucoes; `r_threads` e
  `r_trap_meshrefiner` nao compilam.
- Vazamento do contexto em `r_multifisica_vs_cmesh` ("nao esta na lista de classes permitidas pelo
  cabecalho do contexto") nas duas execucoes.
- O aviso diz "check the errors reported below", mas nenhum erro aparece abaixo.
- `v_malha_1d` e `v_dominio_l` ainda nao compilam.
