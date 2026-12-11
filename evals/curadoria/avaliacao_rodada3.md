# Avaliacao das respostas da rodada 3

33 respostas (18 de teoria, 15 de codigo) do eval das integracoes, commit c1dde6d,
modelo NVIDIA NIM nemotron-3.5-super. Avaliadas pela rubrica de `rubrica.md`.

## Resultado

| | Respostas | Geral | Pertinencia | Correcao | Explicacao | Tamanho | Limpeza |
|---|---:|---:|---:|---:|---:|---:|---:|
| Teoria | 18 | **4.22** | 4.89 | 4.22 | 4.33 | 4.67 | 4.06 |
| Codigo | 15 | **4.07** | 4.73 | 4.33 | 3.53 | 4.13 | 4.73 |
| Total | 33 | **4.15** | 4.82 | 4.27 | 3.97 | 4.42 | 4.36 |

Distribuicao da nota geral: 5.0 (3) · 4.5 (16) · 4.0 (8) · 3.5 (3) · 3.0 (2) · 1.5 (1).

O assistente quase sempre entende a pergunta (pertinencia 4.8). O que mais tira
nota e **explicacao nos programas completos** (3.5) e **limpeza na teoria** (4.1).

## Melhores e piores

- Exemplares (5.0): `t_json_comentarios`, `t_fnmatrix`, `gmsh_em_memoria`.
- Piores: `autovalores_lapack` (1.5, nao compila e logica errada),
  `t_eigen_no_neopz` (3.0, confunde a biblioteca Eigen com as classes de autovalor),
  `c_logger_portatil` (3.0, texto de retry e LOGPZ_DEBUG no lugar de LOGPZ_WARN).

## Padroes e acoes sugeridas

1. **Programas completos sem explicacao** (gmsh_api, laco_tempo_newton,
   convergencia_analitica, refinamento_refpattern, solver_mkl_mumps, json_problem_data).
   Acao: no prompt de codigo, exigir ao final 3–6 linhas "o que cada parte faz",
   no formato de `gmsh_em_memoria`.
2. **Citacao de fontes internas** (t_eigen_nao_simetrica, t_solver_misto,
   t_skyline_nsym_newton, t_erros_poisson, t_refpattern): "documented in the Common
   mistakes section", "verified recipe", "API card", "According to the documentation".
   Acao: regra no system prompt ("afirme o fato, nunca cite recipe/card/documentation/
   context") + limpeza deterministica das frases.
3. **Texto de retry** (t_gmsh_memoria no inicio, c_logger_portatil no fim).
   Acao: limpeza deterministica ja planejada ("The flagged …", "Fixes applied").
4. **Codigo de teoria que nao compila** (t_memoria_tempo sem operator<< para a
   memoria; autovalores_lapack). Acao: na receita de material com memoria, deixar o
   operator<< explicito como obrigatorio; no card/receita do TPZLapackEigenSolver,
   mostrar o fluxo SetMatrixA/B + Solve(TPZVec<CSTATE>) com as matrizes montadas.
5. **Confusao de nomes "eigen"** (t_eigen_no_neopz). Acao: frase na wiki de
   bibliotecas externas: "TPZEigenAnalysis/TPZKrylovEigenSolver resolvem problemas de
   autovalor e nao usam Eigen3; quem usa Eigen3 e TPZEigenSparseMatrix".
6. **Programa que le arquivo sem exemplo do arquivo** (json_problem_data,
   json_com_comentarios). Acao: receita JSON mostrar o problem.json de exemplo
   na resposta.
7. **Artefato do corretor de includes em resposta nao C++** (pyvista_vtk ganhou
   `#include "TPZVTKGenerator.h"` depois do bloco Python). Acao: nao injetar includes
   quando o unico bloco de codigo da resposta nao e C++.
8. **Erros pequenos de nome/logica** (TPZSYsmpMatrixPardiso x TPZFYsmpMatrixPardiso;
   eigen_esparso_neopz imprime "Eigen" no ramo MKL; fDeformedDirections chamado de
   direcao no elemento de referencia). Acao: nenhuma estrutural; acompanhar.

Os comentarios por resposta estao em `avaliacao_rodada3.json`.

## O que ja foi feito

- 1, 2: regras novas no `system_prompt.txt` (fechamento curto dos programas,
  exemplo do arquivo de entrada, nunca citar recipe/card/documentation/context,
  sem placeholders).
- 2, 3: `pipeline/limpeza.py` remove a citacao de fonte interna e troca
  "**Key fix:**" por "**Important:**" (testes em `tests/test_limpeza.py`).
- 5: `wiki/code/external-libraries.md` diz na linha do `USING_EIGEN` que ele nao
  habilita `TPZEigenAnalysis`/`TPZKrylovEigenSolver`. Precisa reindexar a wiki.
- 7: o corretor de includes so insere `#include` na cerca que abre um bloco
  C++; antes o ``` que fechava um bloco Python era tomado como abertura.

Pendentes: 4 (receitas de memoria e do TPZLapackEigenSolver) e 6 (exemplo do
problem.json na receita JSON).
