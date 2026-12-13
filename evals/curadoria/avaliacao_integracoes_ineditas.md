# Integracoes: correcoes (Gmsh, Pardiso) e 10 perguntas ineditas

Data: 2026-12-13. Modelo Fast (`nvidia/nemotron-3.5-super-vl-120b-a12b`), `--executar`, uma rodada.
Avaliador e rubrica iguais aos da rodada 9 (`rubrica.md`), nota geral de 1 a 5.

Mudancas avaliadas (branch `claude/project-thread-fj77sv`, sobre `feature/escolha-modelo`):

1. **Regra `gmsh::initialize`** so avisa quem abre a sessao do Gmsh (`main`, `gmsh::model::add`,
   `geo::`/`occ::`, `mesh::generate`, `gmsh::open`/`merge`). Antes disparava em funcoes que so
   convertem uma malha ja gerada.
2. **Pardiso/MUMPS**: receita `flows/pardiso-sparse-solver-complete-recipe.md` (espelho em
   `reference_solutions/task_24_pardiso_sparse`), compilada e rodada no NeoPZ local. Ele nao tem MKL
   nem MUMPS, entao so o ramo de fallback roda: 1089 equacoes, maximo de u = 0.07367, o valor
   conhecido para -Lap(u) = 1 no quadrado unitario; a variante nao simetrica
   (`TPZSkylineNSymStructMatrix` + `ELU`) da o mesmo. Regra semantica nova: quando a pergunta
   fala de Pardiso/MKL/MUMPS e o codigo chama `SetDirect` sem `TPZSSpStructMatrix`/`TPZSpStructMatrix`
   (ou as versoes MUMPS), avisa que quem escolhe o Pardiso e a matriz estrutural. Ela pega a
   resposta da rodada 9 que tirou 3.0. Wiki reindexada (110 documentos).
3. **10 perguntas ineditas** (`evals/casos_integracao_ineditas.py`), escritas antes de qualquer resposta.

## Perguntas ineditas: 4.05

Checks 27/30. Respostas em `integracao_ineditas_respostas.json`.

| Caso | Biblioteca | Idioma | Tipo | Nota | Comentario |
|---|---|---|---|---|---|
| i_gmsh_ler_msh | Gmsh | pt | teoria | 4.5 | `TPZGmshReader`, versao 4.1, `SetDimNamePhysical`; compila e roda |
| i_gmsh_physical_groups | Gmsh | en | programa | 3.0 | Geometria, grupos fisicos e `synchronize` certos, mas falta `#include <gmsh.h>`: nao compila |
| i_json_comentario_erro | JSON | pt | teoria | 5.0 | Le o erro colado e da a chamada exata `parse(in, nullptr, true, true)` |
| i_json_lista_bcs | JSON | en | snippet | 4.5 | Laco certo com `CreateBC` e `val2` como `TPZManVector` |
| i_eigen_autovalores_densos | Eigen | pt | programa | 4.5 | Compila e roda; copia K antes do `Solve`. Uma frase de duvida sobre `MatrixSolver().Matrix()` |
| i_metis_banda | METIS | pt | snippet | 3.5 | Liga o `EMetis` com guarda, mas vende o METIS como redutor de banda para skyline (e um ordenamento de preenchimento, nao de banda) e diz que `EMetis` compila sem METIS e para em `DebugStop` |
| i_lapack_autovetores | LAPACK | en | snippet | 2.5 | Chamada publica certa (`SolveGeneralisedEigenProblem(w, vetores)`), mas `TPZFMatrix<CTATE>` (erro de digitacao, explicado como se fosse um tipo); a regra semantica do LAPACK disparou em falso e pos um aviso na resposta |
| i_pardiso_aqui | Pardiso | pt | snippet | 4.5 | Troca a matriz estrutural, mantem `ELDLt`, guarda com `PZ_USING_MKL`. Diz que o header so existe com MKL (ele e instalado sempre) |
| i_mumps_nao_simetrico | Pardiso | en | teoria | 4.5 | `TPZSpStructMatrix` + `ELU`, tabela simetrico x nao simetrico, fallback `TPZSkylineNSymStructMatrix` |
| i_pyvista_serie_tempo | PyVista | pt | snippet | 4.0 | Certo, mas `sorted(glob(...))` poe `heat.10.vtk` antes de `heat.2.vtk` |

| Biblioteca | Casos | Nota |
|---|---|---|
| Gmsh | 2 | 3.75 |
| JSON | 2 | 4.75 |
| Eigen | 1 | 4.50 |
| METIS | 1 | 3.50 |
| LAPACK | 1 | 2.50 |
| Pardiso/MUMPS | 2 | 4.50 |
| PyVista | 1 | 4.00 |

| Idioma | Casos | Nota |
|---|---|---|
| Portugues | 6 | 4.33 |
| Ingles | 4 | 3.63 |

Programas: 1/2 compilou e rodou (o do Gmsh caiu por um include).

## As 33 perguntas antigas de integracao: 4.62 -> 4.71

Checks 133/135 (r9: 135/135). Respostas em `integracoes_depois_respostas.json`.

| Caso | r9 | Agora | Por que mudou |
|---|---|---|---|
| solver_mkl_mumps | 3.0 | 4.5 | Usa `TPZSSpStructMatrix`/`TPZSSpStructMatrixMumps` com fallback, como a receita nova |
| sem_wrapper_gmsh | 3.5 | 4.5 | Sem aviso falso do Gmsh e sem negar o `TPZGmshReader` |
| t_gmsh_memoria | 4.0 | 4.5 | Sem aviso falso do Gmsh; resta uma frase de duvida |
| t_skyline_nsym_newton | 4.0 | 5.0 | Sem o nome errado no texto |
| t_nos_pendentes | 4.0 | 5.0 | Sem a duvida sobre `SetAllCreateFunctionsContinuous` |
| c_logger_portatil | 4.0 | 4.5 | Nao contradiz mais o `t_logger` |
| pyvista_vtk, eigen3_interop, t_sign_convention | 4.5 | 5.0 | Sem bloco repetido / frase de duvida |
| gmsh_em_memoria | 5.0 | 3.5 | Nao compila: passa `const int` onde `InsertElement` pede `int&` |
| t_timer | 5.0 | 3.5 | Literal de string sem fechar no trecho |
| eigen_esparso_neopz | 5.0 | 4.5 | Faltam includes (`<iostream>`, `MMeshType.h`) |
| t_eigen_nao_simetrica | 5.0 | 4.5 | Cita o caminho de um patch interno do repositorio |
| demais 20 | | igual | |

O ganho de 0.09 vem das tres respostas que a correcao atacou (`solver_mkl_mumps`,
`sem_wrapper_gmsh`, `t_gmsh_memoria`: +3.0 pontos somados). As outras mudancas, para cima e
para baixo, sao variacao normal do modelo entre rodadas: os dois programas que nao compilaram
(`gmsh_em_memoria`, `t_timer`) nao tem relacao com as mudancas.

**Aviso falso do Gmsh**: sumiu. Nenhuma das 43 respostas (33 antigas + 10 ineditas) recebeu o aviso
de `gmsh::initialize`; na rodada 9 ele aparecia em `t_gmsh_memoria` e `sem_wrapper_gmsh`.

## Achados para depois (nao corrigidos: este conjunto e de medida)

- A regra "LAPACK eigen solver - public API" dispara em `SolveGeneralisedEigenProblem(w, vetores)`,
  que e publica; so as sobrecargas com as matrizes (`(A, B, w)`) sao protegidas.
- O prompt nao lembra o `#include <gmsh.h>` quando o programa usa a API do Gmsh; o retry com
  raciocinio passou de 120 s e foi abandonado.
- Respostas sobre Pardiso dizem que `TPZSSpStructMatrix.h` so existe com MKL; o header e instalado
  sempre, so a matriz Pardiso depende da macro.
