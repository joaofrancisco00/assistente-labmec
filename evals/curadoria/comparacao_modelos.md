# Comparacao de modelos na reserva

Codigo do commit 49ea8f2 (busca bilingue), o mesmo da rodada 9. So muda o modelo, via `NVIDIA_MODEL`.
Reserva (30 perguntas) com `--executar`, uma execucao por modelo. Avaliador e rubrica iguais aos da
rodada 9 (`rubrica.md`, nota geral de 1 a 5, julgamento e nao media).

Arquivos: `comparacao_modelos.json` (resumos e nota por caso), `comparacao_ultra_reserva.json` e
`comparacao_kimi_reserva.json` (respostas brutas). A base e `rodada9_reserva_1.json` e `_2.json`.

## Quem rodou

| Modelo | Respondidas | Observacao |
|---|---|---|
| `nvidia/nemotron-3.5-super-vl-120b-a12b` (atual) | 30 + 30 | rodada 9, duas execucoes |
| `nvidia/nemotron-3-ultra-550b-a55b` | 30 | sem erros de API |
| `moonshotai/kimi-k3.1-pro` | 23 | 17 deram 503 (fila cheia na NVIDIA) na 1a passada; repetidas uma vez, 10 responderam. As 7 que falharam duas vezes ficam de fora: `r_trap_navier`, `r_bc_sem_material`, `r_createbc_val2`, `r_integral_solucao`, `r_valor_no_ponto`, `r_gmres_jacobi`, `r_imprimir_rigidez` |
| `mistralai/mistral-large-4-1t-a52b` | 0 | as 30 voltaram 400 `DEGRADED function cannot be invoked`: o endpoint estava fora do ar do lado da NVIDIA. Conferido de novo depois do kimi, mesmo erro. Nao avaliado |

## Correcao na nota da rodada 9

Ao avaliar os programas apareceu um erro que a rodada 9 deixou passar: `CreateGeoMeshOnGrid` numera as
bordas na ordem dos lados do quadrilatero, **bottom, right, top, left** (`TPZGeoMeshTools.cpp`, `SetBC` nos
lados 4 a 7; a wiki `code/tpzbndcond.md` ja diz isso). O nemotron-3.5 e o nemotron-3-ultra escrevem
`{EDomain, EBCLeft, EBCRight, EBCBottom, EBCTop}`: o programa compila e roda, mas a condicao "da esquerda"
cai na borda de baixo. Na viga, o nemotron-3.5 engasta as quatro bordas.

Apliquei o mesmo criterio a todos (correcao 2; nota 2.5, ou 2.0 na viga, onde o problema resolvido e outro).
Na rodada 9 isso afeta `r_poisson_retangulo`, `r_darcy_misto_pt` e `r_viga_gravidade` nas duas execucoes:

| nemotron-3.5 | Publicada | Corrigida |
|---|---|---|
| Reserva 1 | 4.15 | **3.90** |
| Reserva 2 | 4.13 | **3.95** |

O kimi acertou a ordem nos tres programas (na viga ele acha a borda esquerda pelas coordenadas).

## Resultado

Todas as 30 perguntas (kimi nao entra, faltam 7):

| Modelo | Nota | Correcao | Teoria | Snippet | Programa | Checks |
|---|---|---|---|---|---|---|
| nemotron-3.5, reserva 1 (corrigida) | 3.90 | 3.97 | 4.05 | 3.75 | 3.40 | 78/83 |
| nemotron-3.5, reserva 2 (corrigida) | 3.95 | 4.00 | 4.12 | 3.75 | 3.40 | 74/83 |
| nemotron-3-ultra | 3.88 | 3.90 | 3.98 | 4.00 | 3.40 | 75/83 |

As mesmas 23 perguntas que o kimi respondeu (comparacao justa entre os tres):

| Modelo | Nota | Correcao | Teoria | Snippet | Programa | Pergunta pt | Pergunta en |
|---|---|---|---|---|---|---|---|
| nemotron-3.5, reserva 1 | 3.83 | 3.91 | 3.97 | 3.75 | 3.40 | 3.59 | 4.04 |
| nemotron-3.5, reserva 2 | 3.87 | 3.96 | 4.03 | 3.75 | 3.40 | 3.86 | 3.88 |
| nemotron-3-ultra | 3.91 | 3.91 | 4.03 | 4.25 | 3.40 | 3.59 | 4.21 |
| **kimi-k3.1-pro** | **4.89** | **4.96** | **4.91** | **4.75** | **4.90** | **4.86** | **4.92** |

(11 das 23 perguntas estao em portugues, 12 em ingles. Programas: os 5 compilaram e rodaram nos tres modelos.)

## Tempo, vazias e tentativas

| Modelo | Mediana | p90 | Maximo | Tentativas | Vazias |
|---|---|---|---|---|---|
| nemotron-3.5, reserva 1 (30) | 19.4 s | 165.1 s | 196 s | 1.43 | 0 |
| nemotron-3.5, reserva 2 (30) | 27.6 s | 144.6 s | 180 s | 1.50 | 0 |
| nemotron-3-ultra (30) | 32.9 s | 88.9 s | 176 s | 1.27 | 0 |
| kimi-k3.1-pro (23) | 212.1 s | 471.9 s | 1612 s | 1.22 | 0 (7 sem resposta por 503) |

O tempo do kimi inclui a espera na fila da NVIDIA (os 503 e as novas tentativas do pipeline) e o
raciocinio do modelo, que vem ligado por padrao (o pipeline so desliga o thinking dos nemotron, minimax e z-ai).
A traducao da pergunta para a busca tambem usa o modelo; na primeira pergunta ela estourou o prazo e a busca
foi feita com a pergunta original. Mesmo descontando a fila, ele e varias vezes mais lento: 2 a 8 minutos por
resposta, com um pico de 27 minutos na viga.

## Idioma da resposta

Perguntas em portugues respondidas em portugues: nemotron-3.5 9/14 e 10/14, ultra 7/14, kimi 0/11.
O kimi responde sempre em ingles, que e o idioma do prompt e da interface; a rubrica nao penaliza isso,
mas quem pergunta em portugues nota.

## O que diferencia os modelos

Kimi-k3.1-pro (4.89): acerta onde os dois nemotron erram ha varias rodadas.
- `r_phi_dphix`: dphix sao derivadas nos eixos do elemento, nao no elemento mestre (ultra erra).
- `r_geoel_compel` 5.0 (nemotron 2.5 a 3.5): motivos certos, inclusive pai de refinamento e `LoadReferences`.
- `r_threads` 5.0 (nemotron 2.5 a 3.0): `TPZSpStructMatrix<STATE, TPZStructMatrixOT<STATE>>`, compila, sem "verifique se existe".
- `r_refinou_depois` 5.0: manda criar uma cmesh nova (ultra diz que `LoadReferences` apaga os elementos velhos, errado).
- `r_trap_meshrefiner` 4.5 (nemotron 2.5 a 3.0): nega sem inventar API.
- Ordem das bordas certa nos programas; nenhuma resposta com vazamento do contexto ou aviso de rascunho.

Nemotron-3-ultra (3.88): praticamente empata com o nemotron-3.5 corrigido, mais rapido no p90 (89 s contra 145 a 165 s).
- Melhor que o 3.5: `r_multifisica_vs_cmesh` sem o vazamento do contexto, `r_default_porder` cita `SetDefaultOrder`.
- Pior: `r_phi_dphix` (2.5), `r_trap_abaqus` vaza "conforme o contexto fornecido" e diz que `TPZVTKGeoMesh` le VTK,
  `r_bc_sem_material` sugere quatro BCs com o mesmo id (aborta em `InsertMaterialObject`).
- Erros em comum com o 3.5: `r_gmres_jacobi` com `TPZSkylineStructMatrix` (simetrica) para sistema nao simetrico,
  `r_integral_solucao` e `r_trap_meshrefiner` com metodos inexistentes (com aviso), ordem das bordas.

## Conclusao

- Em qualidade, o kimi-k3.1-pro esta num patamar acima: 4.89 contra cerca de 3.9 dos dois nemotron nas mesmas
  23 perguntas, com correcao 4.96. O nemotron-3-ultra nao vale a troca: mesma nota do 3.5, com mais vazamentos.
- O custo do kimi e o tempo e a disponibilidade: mediana de 3.5 minutos, 7 de 30 perguntas sem resposta por 503
  mesmo com uma repeticao, e respostas sempre em ingles. Do jeito que esta hoje na NVIDIA, nao serve como modelo
  padrao para uso interativo. Vale como modelo de revisao ou para tentar de novo quando a fila estiver menor.
- A amostra e pequena (uma execucao, 23 perguntas para o kimi) e o avaliador e um so; a diferenca de 1 ponto e
  grande demais para ser ruido, mas as notas exatas podem variar 0.1 a 0.2 entre execucoes, como na rodada 9.
- Achado para o projeto, independente do modelo: os dois nemotron ignoram a ordem das bordas do
  `CreateGeoMeshOnGrid` mesmo com a wiki certa. Uma regra semantica que avise quando `EBCLeft` vem logo depois de
  `EDomain` em `matIds` pegaria esse erro, que compila e roda e por isso passa pelos checks.
- Mistral-large-4 fica para quando a NVIDIA reativar o endpoint.
