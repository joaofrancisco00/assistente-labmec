# Avaliacao das respostas da rodada 4

33 respostas (18 de teoria, 15 de codigo) do eval das integracoes, commit d475116
(limpeza de vazamentos, fechamento curto nos programas, proibicao de citar fontes
internas, correcao do corretor de includes), modelo NVIDIA NIM nemotron-3.5-super,
sem cache. Avaliadas pela mesma rubrica (`rubrica.md`) e do mesmo jeito da rodada 3.

## Rodada 3 x rodada 4

| | Geral | Pertinencia | Correcao | Explicacao | Tamanho | Limpeza |
|---|---:|---:|---:|---:|---:|---:|
| Teoria r3 | 4.22 | 4.89 | 4.22 | 4.33 | 4.67 | 4.06 |
| Teoria r4 | **4.50** | 4.89 | 4.33 | 4.56 | 4.83 | 4.94 |
| Codigo r3 | 4.07 | 4.73 | 4.33 | 3.53 | 4.13 | 4.73 |
| Codigo r4 | **4.57** | 4.80 | 4.53 | 4.73 | 4.33 | 5.00 |
| Total r3 | 4.15 | 4.82 | 4.27 | 3.97 | 4.42 | 4.36 |
| Total r4 | **4.53** | 4.85 | 4.42 | 4.64 | 4.61 | 4.97 |

Checks: teoria 44/45 nas duas rodadas (r3 falhava sem_wrapper_gmsh por causa do
regex; r4 falha t_logger/log4cxx), codigo 87/90 nas duas (autovalores_lapack).

Distribuicao da nota geral na r4: 5.0 (16) · 4.5 (13) · 4.0 (1) · 3.0 (1) ·
2.5 (1) · 1.5 (1). Na r3 eram 3 notas 5.0.

## O que as correcoes resolveram

- **Explicacao nos programas** subiu de 3.53 para 4.73: todos os programas completos
  agora terminam com "What each part does" (json_problem_data ainda ganhou o
  problem.json de exemplo).
- **Limpeza** subiu de 4.36 para 4.97: nenhum "The flagged issue", "Fixes applied",
  "verified recipe", "API card" ou "documentation" nas 33 respostas; o #include solto
  na resposta Python sumiu.
- Maiores ganhos: c_logger_portatil (+2.0), t_gmsh_memoria (+1.5),
  t_memoria_tempo (+1.0, agora com operator<<), json_problem_data (+1.0).

## O que piorou

1. **t_logger (4.0 -> 3.0, falha no check log4cxx)**: manda guardar o proprio
   `#include "pzlog.h"` com `#ifdef PZ_LOG`. Como PZ_LOG vem de pz_config.h, o log
   nunca liga. Nao cita USING_LOG4CXX. (A resposta c_logger_portatil diz o certo.)
2. **t_eigen_no_neopz (3.0 -> 2.5)**: a frase nova da wiki nao chegou a resposta;
   continua dizendo que TPZKrylovEigenSolver/TPZEigenAnalysis usam Eigen e agora
   ainda poe os includes deles sob `#ifdef PZ_USING_EIGEN`.
3. Leves (-0.5): t_json_comentarios ficou sem o programa de exemplo (ainda boa);
   gmsh_em_memoria e gmsh_api justificam ELDLt "porque a matriz e SPD" na secao
   nova "Non-obvious choices" (para SPD o natural seria Cholesky). A secao nova
   traz justificativas inventadas de vez em quando.

## Piores respostas da r4

| Caso | Nota | Problema |
|---|---:|---|
| autovalores_lapack | 1.5 | nao compila (an.EigenSolver() sem `<STATE>`, TPZVec<STATE> em vez de CSTATE) |
| t_eigen_no_neopz | 2.5 | confunde a biblioteca Eigen com as classes de autovalor |
| t_logger | 3.0 | poe o `#include "pzlog.h"` dentro de `#ifdef PZ_LOG` |

## Acoes sugeridas

- Receita do TPZLapackEigenSolver com o fluxo completo (montagem K/M, SetMatrixA/B,
  SetAsGeneralised, Solve(TPZVec<CSTATE>)): e a pior resposta ha 4 rodadas.
- Card/receita de log: deixar explicito que pzlog.h existe sempre e so o uso vai sob
  `#ifdef PZ_LOG`; regra semantica para `#ifdef PZ_LOG` antes de `#include "pzlog.h"`.
- Eigen x autovalor: a correcao na wiki nao basta; precisa de regra semantica ou
  de entrar no card de TPZEigenAnalysis/TPZKrylovEigenSolver.
- Pedir no prompt que "Non-obvious choices" so apareca quando houver escolha real,
  para evitar justificativa inventada.

## Errata (revisao depois da primeira versao)

- **eigen_esparso_neopz** passou de 2.5 para 4.5: o codigo estava certo. O erro
  "'TPZSkylineStructMatrix' was not declared" vinha do verificador, que deixava o
  bloco `#if/#else` so de includes dentro do `main()` gerado para o trecho.
- **t_skyline_nsym_newton** passou de 5.0 para 4.5: o validador acertou ao acusar
  `TPZSkylineNSymMatrix`, que nao existe (a classe e `TPZSkylNSymMatrix`); a
  primeira versao chamava isso de falso positivo.
- **autovalores_lapack**: `EigenSolver()` existe, mas e template; o erro e chamar
  sem `<STATE>`.

Notas e comentarios por resposta em `avaliacao_rodada4.json`.

## O que foi feito depois da rodada 4

- Autovalores: o mapa de intencao nao poe mais `TPZEigenAnalysis` no contexto
  (ele puxava o modelo para `an.EigenSolver()`), e duas regras semanticas novas
  exigem `TPZVec<CSTATE>` e o fluxo `SetMatrixA/SetMatrixB` com K e M montadas.
- Eigen x autovalor: perguntas sobre a biblioteca Eigen ("USING_EIGEN", "Eigen
  library", "use Eigen") agora trazem `TPZEigenSparseMatrix` e
  `TPZSSpStructMatrix`, nao as classes de autovalor.
- Log: `utilities.md` diz que `#include "pzlog.h"` fica fora do `#ifdef PZ_LOG`,
  e uma regra semantica acusa o include dentro da guarda.
- Snippet do Eigen esparso: o codigo estava certo; o verificador e que deixava o
  bloco `#if/#else` so de includes dentro do `main()` gerado. Corrigido em
  `pipeline/compilation.py` (a regra semantica que acusava o header no `#else`
  saiu no merge, porque reprovava codigo correto).
- Receita da classe rara: classe citada pelo nome que aparece em ate 2 receitas
  puxa a receita (a do LAPACK perdia a vaga para receitas de Poisson); cards
  novos de `TPZLogger`, `TPZEigenAnalysis` e `TPZLapackEigenSolver`.
- Fechamento dos programas: o system prompt pede so justificativas certas
  (ECholesky exige SPD; ELDLt tambem serve para simetrica indefinida).
- Correcoes desta avaliacao: ver a Errata acima.
