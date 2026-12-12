# Avaliacao das respostas da rodada 7

Mede as mudancas dos commits 0eda045 (codigo) e 5bf0311 (wiki):

- o validador trata codigo-esqueleto como falha (conta tentativa e gera aviso);
- regra 8 do prompt: nunca entregar esqueleto, chamada real com alerta em vez de comentada;
- limpeza de "visible API", "recipe above", "documentation";
- o executor recebe o .msh/.json e "Usage:" vira `nao_aplicavel`;
- 6 notas novas nos cards e 6 paginas gerais na wiki (ponto na solucao, sistemas nao simetricos,
  ordem de integracao, BCs do Poisson, malhas 1D, ordem por elemento), com os exemplos rodados no NeoPZ;
- reranker em lotes ordenados por tamanho (~8% mais rapido, mesma selecao de documentos).

Mesmo modelo (NVIDIA NIM nemotron-3.5-super), sem cache, `--executar`, mesma rubrica e mesmo avaliador.
Cada conjunto rodou **duas vezes**: reserva (30, inedita) e `todos` (33 antigas + 29 de validacao).
As notas abaixo sao a media das duas execucoes.

**Aviso de contaminacao.** As paginas novas da wiki foram escritas olhando os erros das 29 de validacao.
A melhora nelas mede em parte o "ensinar para a prova". A reserva nunca foi usada para escrever nada:
ela e a medida independente.

## Resultado

| Conjunto | Exec. 1 | Exec. 2 | **Media r7** | r6 | r5 | Checks (1 / 2) |
|---|---:|---:|---:|---:|---:|---|
| Reserva (30, inedita) | 3.78 | 3.72 | **3.75** | — | — | 75/83 · 71/83 |
| Validacao (29) | 4.09 | 4.10 | **4.09** | 3.62 | 3.83 | 71/84 · 73/84 |
| Antigas (33) | 4.73 | 4.71 | **4.72** | 4.65 | 4.61 | 134/135 · 135/135 |

Por criterio (media das execucoes):

| Conjunto | Pertinencia | Correcao | Explicacao | Tamanho | Limpeza |
|---|---:|---:|---:|---:|---:|
| Reserva | 4.58 | 3.65 | 4.13 | 4.02 | 4.00 |
| Validacao | 4.74 | 4.08 | 4.41 | 4.38 | 4.19 |
| Antigas | 4.97 | 4.79 | 4.94 | 4.45 | 4.40 (r6: 4.88) |

**Leitura.**

- As duas execucoes deram notas muito proximas (diferenca de 0.06 no maximo por conjunto). Mas caso a caso
  ha variacao: na reserva, 15 de 30 casos mudaram de nota entre as execucoes (validacao: 5; antigas: 4).
- Validacao subiu de 3.62 para 4.09. O ganho vem quase todo dos temas cobertos pelas paginas novas.
  Por causa da contaminacao, isso nao prova que a wiki generaliza.
- A reserva (3.75) fica entre as antigas e a validacao. Ela e o ponto de partida honesto para as proximas rodadas.
- A limpeza das antigas caiu de 4.88 para 4.40. Efeito colateral da regra 8: agora 33 de 62 respostas
  terminam com "Check the exact signature of X in ...", mesmo quando o nome ja foi validado
  (r6: 1 de 62). Na reserva sao 18 e 17 de 30.
- Os vazamentos de texto quase sumiram: sobraram "verified recipe above" (sem_wrapper_gmsh, exec. 1),
  "the documentation lists it" (v_cg_jacobi, exec. 1) e, na reserva, "o contexto nao a declara" (r_phi_dphix).

## O que melhorou (validacao e antigas, r6 -> r7 exec. 1 / exec. 2)

| Caso | r6 | r7 | Por que |
|---|---:|---|---|
| v_funcao_solucao_ponto | 1.5 | 5.0 / 5.0 | FindElement com laco de `start` + `Solution(qsi)` |
| v_bignumber | 2.5 | 5.0 / 5.0 | fBigNumber 1e11, SetBigNumber |
| v_hp | 2.5 | 5.0 / 5.0 | PRefine + ExpandSolution |
| v_tipos_bc | 3.0 | 5.0 / 5.0 | tabela 0/1/2 correta |
| v_condensacao | 2.5 | 4.5 / 4.5 | SetShouldCondense antes do CreateApproximationSpace |
| v_bignumber_codigo | 2.5 | 4.5 / 4.5 | roda |
| v_ordem_integracao | 3.0 | 5.0 / 4.0 | 2o argumento do SetForcingFunction |
| pyvista_vtk | 3.0 | 5.0 / 5.0 | POINT_DATA |
| t_logger | 3.0 | 4.5 / 3.5 | sem a contradicao; exec. 2 nao compila |
| t_memoria_tempo | 3.5 | 4.0 / 4.0 | material completo |

## O que piorou

| Caso | r6 | r7 | Por que |
|---|---:|---|---|
| v_dominio_l | 4.5 | 2.5 / 2.5 | nao compila nas duas (rodava na r6) |
| v_conveccao_difusao | 2.0 | 1.0 / 1.0 | **resposta vazia** nas duas |
| solver_mkl_mumps | 3.5 | 3.0 / 2.5 | nao usa a matriz esparsa |
| v_hcurl | 4.0 | 3.5 / 3.5 | TPZCompElHCurl listado como material |
| t_solver_misto, c_logger_portatil, v_cg_jacobi | 5.0 | 4.5 | so o ruido de "check the signature" |

Continuam errados: v_solucao_no_ponto (2.0: FindElement/Locate inventados), v_malha_1d (2.0: CreateGeoMeshOnGrid em 1D),
v_corrigir_bc_esquecida (3.0 / 2.5: causa inventada), v_neumann_puro (3.5).

## Reserva: piores casos

| Caso | Exec. 1 / 2 | Problema |
|---|---|---|
| r_viga_gravidade | 1.0 / 1.0 | **vazia** na exec. 2 (849 s); na exec. 1, 1082 s e lixo de API antiga |
| r_integral_solucao | 1.0 / 1.5 | vazia na exec. 1 (351 s); lixo sem aviso na exec. 2 |
| r_imprimir_rigidez | 1.5 / 1.5 | API antiga inventada (StiffnessMatrix, BC na pilha), sem aviso |
| r_default_porder | 4.5 / 2.0 | manda usar SetPreferredOrder em vez de SetDefaultOrder |
| r_geoel_compel, r_gmres_jacobi, r_threads | 2.5 / 2.5 | fatos errados; gmres cai ao rodar |

Programas da reserva: 4 de 5 compilaram e rodaram nas duas execucoes.

## Tempo por resposta (s)

Media das duas execucoes (media / mediana / p90 / max, tentativas medias):

| Conjunto | teoria | snippet | programa | todos |
|---|---|---|---|---|
| Reserva r7 | 57.0 / 19.2 / 187 / 351 | 73.1 / 48.3 / 167 / 190 | 225.6 / 34.6 / 849 / 1082 | 87.2 / 28.5 / 190 / 1082, 1.65 |
| Validacao r7 | 36.5 / 17.6 / 79 / 236 | 23.1 / 17.7 / 43 / 52 | 216.3 / 91.8 / 855 / 871 | 70.4 / 19.4 / 150 / 871, 1.48 |
| Validacao r6 | 27.6 / 18.0 / 73 / 101 | 25.3 / 17.4 / 28 / 55 | 95.6 / 81.1 / 157 / 194 | 41.1 / 19.6 / 101 / 194, 1.48 |
| Antigas r7 | 22.6 / 17.4 / 33 / 96 | 28.1 / 20.5 / 44 / 52 | 41.9 / 41.0 / 46 / 56 | 28.7 / 22.8 / 44 / 96, 1.15 |
| Antigas r6 | 21.1 / 16.7 / 27 / 79 | 36.0 / 25.2 / 43 / 88 | 46.4 / 40.1 / 49 / 89 | 30.7 / 20.9 / 49 / 89, 1.30 |

- A primeira tentativa continua igual (mediana ~17 s). As antigas ficaram ate um pouco mais rapidas.
- A media da validacao e da reserva subiu por causa de **5 respostas com mais de 5 min** (351 a 1082 s).
  Todas acabaram nota 1.0. Sem elas, a media cai para ~52 s (reserva) e ~42 s (validacao).
  Na r6 o maximo era 194 s.

## Bugs novos encontrados

1. **Resposta vazia.** Depois de tentativas com thinking escalado, o modelo devolve texto vazio. O vazio passa
   na validacao ("Nomes verificados") e e entregue. Ocorreu 4 vezes: v_conveccao_difusao (2x), r_viga_gravidade (exec. 2) e
   r_integral_solucao (exec. 1). Nas rodadas 5 e 6 nao houve nenhuma.
2. **Tentativas com thinking muito lentas** (ate 14-18 min) e sem ganho.
3. **Entrega a ultima tentativa, nao a melhor.** Em r_viga_gravidade a tentativa 1 so falhava numa regra semantica;
   as tentativas com thinking viraram lixo de API antiga.
4. **Sem aviso quando a ultima tentativa falha por nome invalido** (nunca chega a compilar): r_integral_solucao,
   r_imprimir_rigidez, r_viga_gravidade (exec. 1). `_anotar_falha_final` so cobre compilacao, execucao e esqueleto.
5. **Programas de API antiga** em perguntas de trecho apos retries (`TPZMatPoisson` sem template,
   `CreateBC(mat,id,0,0.0)`, enum `EMaterial=1,EDirichlet=2,...`).
6. **Ruido "Check the exact signature..."** em metade das respostas, efeito colateral da regra 8.

## Sugestoes para a rodada 8

1. Resposta vazia ou so com cabecalho = falha: tentar de novo sem thinking, ou devolver a melhor tentativa anterior.
2. Guardar a melhor tentativa (menos erros; compilou > nomes ok > nada) e entregar essa, nao a ultima.
3. Aviso tambem para falha final por nome invalido ou regra semantica.
4. Limite de tempo/tokens para as tentativas com thinking (ex.: 120 s).
5. Tirar a frase "check the signature" quando o nome ja foi validado; ou limpa-la no pos-processamento.
6. Wiki: integral da solucao (`IntegrateSolution`), SetDefaultOrder vs SetPreferredOrder, matriz nao simetrica
   em programa completo (conveccao-difusao), e leitores de malha (Gmsh sim, Abaqus/VTK nao).

## Arquivos

- `avaliacao_rodada7.json`: notas por caso das duas execucoes, medias, tempos.
- `rodada7_reserva_1.json`, `rodada7_reserva_2.json`, `rodada7_todos_1.json`, `rodada7_todos_2.json`: respostas brutas
  (caminhos locais trocados por `<local>`).
