# Uso real do NeoPZ no LabMeC x cobertura do assistente

Data: 2026-12-13. Objetivo: medir o quanto o assistente cobre o NeoPZ como ele e usado de fato
nos projetos de pesquisa do laboratorio, e nao so nas perguntas que nos mesmos escrevemos.

## Projetos analisados

Dez repositorios publicos da organizacao `labmec` no GitHub que usam o NeoPZ (o proprio `neopz`
ficou de fora), escolhidos pelos commits mais recentes. Clone raso (`--depth 1`, sem submodulos)
em `Documents/programming/labmec-real`, so leitura; nenhum codigo deles entrou neste repositorio.

| Repositorio | Commit | Ultimo commit | Linhas C++ |
|---|---|---|---|
| Biot | 5c2fbeb | 2026-12-09 | 31451 |
| Vugs | 98ba6bf | 2026-12-08 | 31437 |
| subFlow | 792c4a8 | 2026-12-06 | 36850 |
| wgma | e9ae5a9 | 2025-12-01 | 28473 |
| Iterative-Saddle_Point | 317b0c6 | 2026-03-27 | 30063 |
| DiffusionAdvection | 92ed7e3 | 2026-07-08 | 3710 |
| mixed-hybrid-stokes | 616a595 | 2024-12-13 | 33062 |
| phase-field | 7ca3cfc | 2025-01-11 | 1428 |
| ErrorEstimation | 6ca13c3 | 2021-03-29 | 26500 |
| divfreebubbles | ec775c0 | 2021-10-25 | 6136 |

As linhas incluem copias de bibliotecas header-only que alguns projetos trazem junto
(o `json.hpp` do nlohmann sozinho tem ~25 mil linhas).

A contagem e feita por `evals/uso_real/analisar_uso_real.py` (saida em `evals/uso_real/uso_real.json`):
`TPZ*` por projeto e por ocorrencia, `#include` e `CMakeLists.txt` para as bibliotecas,
e expressoes regulares para os padroes. Cobertura do assistente:

- **card**: a classe tem pagina propria na wiki (`wiki/classes/<Classe>.md` ou `wiki/code/<classe>.md`);
- **citada na wiki**: o nome aparece em qualquer pagina da wiki (receita, conceito ou card);
- **whitelist**: o validador sabe que a classe existe (`banco_chroma_develop/whitelist.txt`);
- **receita**: o padrao tem receita completa em `wiki/flows` (espelhada em `reference_solutions`)
  ou pagina de conceito.

## Resumo

| Medida | Resultado |
|---|---|
| Top 50 classes com card proprio | **23/50 (46%)**; no top 20, 13/20 |
| Top 50 classes citadas em alguma pagina da wiki | 47/50 (94%) |
| Top 50 classes na whitelist do validador | 50/50 |
| Padroes encontrados com receita ou pagina | **17/23 (74%)** |
| Bibliotecas externas usadas | 11; 5 com integracao compilavel, 8 citadas na wiki |
| 10 perguntas de uso real, modelo Fast | **3.35/5** (integracoes antigas: 4.62) |

Leitura: o vocabulario esta quase todo coberto (94% das classes aparecem na wiki e 100% sao
conhecidas do validador), mas o que os projetos fazem *em volta* do basico (materiais nulos e
multiplicadores de Lagrange, `TPZGeoElBC`, condensacao, grupos de elementos, precondicionadores)
tem pouca explicacao propria, e e ai que as respostas erram.

Sem card, mas usadas em 6 ou mais dos 10 projetos: `TPZFMatrix`, `TPZFNMatrix`, `TPZMaterial`,
`TPZNullMaterial`, `TPZConnect`, `TPZCompEl`, `TPZStack`, `TPZSSpStructMatrix`, `TPZCompElSide`,
`TPZMatBase`, `TPZGeoElBC`, `TPZMatCombinedSpacesT`, `TPZAxesTools`, `TPZAnalyticSolution`,
`TPZMultiphysicsInterfaceElement`, `TPZNullMaterialCS`, `TPZRefPatternDataBase`,
`TPZInterpolatedElement`, `TPZElementGroup`, `TPZSkylineStructMatrix`, `TPZLagrangeMultiplier`.
Nem citadas na wiki: `TPZCompElSide`, `TPZNullMaterialCS`, `TPZElementGroup`.

Padroes sem receita: elementos de interface/DG (7 projetos), fraturas (4), numeros complexos
(3, `wgma`), solver iterativo com precondicionador (2), geometria nao linear/`TPZGeoBlend` (2),
testes Catch2 (1).

Bibliotecas sem cobertura: Boost e CGAL (`ErrorEstimation`), PETSc e SLEPc (`wgma`).
MKL/Pardiso aparece em 5 projetos e LAPACK em 3; ambos so tem pagina na wiki, nao integracao
compilavel no assistente (o NeoPZ local nao tem MKL). Nenhum projeto usa a API do Gmsh, Eigen,
VTK, HDF5 ou pybind11 diretamente; nove leem malhas `.msh` com `TPZGmshReader`.

Opcoes de CMake vistas nos `CMakeLists.txt` dos projetos: `USING_LAPACK` (2), `USING_MKL`/`PZ_USING_MKL`
(1 cada), `USING_LOG4CXX`, `USING_SLEPC`, mais opcoes proprias de cada projeto (`BUILD_TESTS`,
`BUILD_UNISIM_PROJECT`...). Quase todos so fazem `find_package(NeoPZ)` e herdam as opcoes do NeoPZ instalado.

## Classes mais usadas (top 50)

Ordenadas por numero de projetos e depois por ocorrencias.

| Classe | Projetos | Ocorrencias | Card | Citada na wiki |
|---|---|---|---|---|
| `TPZVec` | 10 | 2037 | sim | sim |
| `TPZCompMesh` | 10 | 1371 | sim | sim |
| `TPZFMatrix` | 10 | 1344 | — | sim |
| `TPZGeoMesh` | 10 | 886 | sim | sim |
| `TPZManVector` | 10 | 876 | sim | sim |
| `TPZFNMatrix` | 10 | 672 | — | sim |
| `TPZGeoEl` | 10 | 431 | sim | sim |
| `TPZMaterial` | 10 | 334 | — | sim |
| `TPZNullMaterial` | 10 | 210 | — | sim |
| `TPZConnect` | 10 | 133 | — | sim |
| `TPZStepSolver` | 10 | 105 | sim | sim |
| `TPZLogger` | 10 | 93 | sim | sim |
| `TPZMaterialDataT` | 9 | 673 | sim | sim |
| `TPZCompEl` | 9 | 529 | — | sim |
| `TPZGeoElSide` | 9 | 450 | sim | sim |
| `TPZMultiphysicsCompMesh` | 9 | 350 | sim | sim |
| `TPZLinearAnalysis` | 9 | 247 | sim | sim |
| `TPZStack` | 9 | 215 | — | sim |
| `TPZVTKGeoMesh` | 9 | 177 | sim | sim |
| `TPZBndCondT` | 9 | 148 | sim | sim |
| `TPZMaterialData` | 9 | 122 | sim | sim |
| `TPZSSpStructMatrix` | 9 | 90 | — | sim |
| `TPZGmshReader` | 9 | 89 | sim | sim |
| `TPZRegisterClassId` | 9 | 49 | — | sim |
| `TPZVTKGenerator` | 8 | 181 | sim | sim |
| `TPZCompElSide` | 8 | 166 | — | **nao** |
| `TPZMixedDarcyFlow` | 8 | 89 | sim | sim |
| `TPZMatBase` | 8 | 88 | — | sim |
| `TPZGeoElBC` | 8 | 57 | — | sim |
| `TPZMatCombinedSpacesT` | 8 | 49 | — | sim |
| `TPZAxesTools` | 8 | 44 | — | sim |
| `TPZGeoMeshTools` | 8 | 31 | sim | sim |
| `TPZMatCombinedSpaces` | 8 | 29 | — | sim |
| `TPZBndCond` | 7 | 202 | sim | sim |
| `TPZAnalyticSolution` | 7 | 64 | — | sim |
| `TPZGenGrid2D` | 7 | 51 | sim | sim |
| `TPZMultiphysicsInterfaceElement` | 7 | 45 | — | sim |
| `TPZNullMaterialCS` | 7 | 39 | — | **nao** |
| `TPZRefPatternDataBase` | 7 | 32 | — | sim |
| `TPZAutoPointer` | 6 | 732 | sim | sim |
| `TPZInterpolatedElement` | 6 | 220 | — | sim |
| `TPZDarcyFlow` | 6 | 89 | sim | sim |
| `TPZElementGroup` | 6 | 62 | — | **nao** |
| `TPZMatErrorCombinedSpaces` | 6 | 43 | — | sim |
| `TPZIntPoints` | 6 | 34 | — | sim |
| `TPZSkylineStructMatrix` | 6 | 31 | — | sim |
| `TPZLagrangeMultiplier` | 6 | 25 | — | sim |
| `TPZRefPatternTools` | 6 | 10 | — | sim |
| `TPZSimpleTimer` | 5 | 235 | — | sim |
| `TPZCompMeshTools` | 5 | 82 | sim | sim |

## Padroes de uso

| Padrao | Projetos (de 10) | Receita/pagina da wiki |
|---|---|---|
| pos-processamento VTK (TPZVTKGenerator/DefineGraphMesh) | 10 | `poisson2d-complete-recipe.md` |
| solver esparso (TPZSSpStructMatrix/TPZSpStructMatrix) | 10 | `pardiso-sparse-solver-complete-recipe.md` |
| malha multifisica (TPZMultiphysicsCompMesh) | 9 | `multiphysics-material-complete-recipe.md` |
| leitura Gmsh (TPZGmshReader) | 9 | `gmsh-reader-complete-recipe.md` |
| convergencia com solucao analitica (TPZAnalyticSolution/PostProcessError) | 9 | `convergence-analytic-complete-recipe.md` |
| material proprio (herda TPZMatBase) | 8 | `custom-material-complete-recipe.md` |
| material de espacos combinados (TPZMatCombinedSpacesT) | 8 | `multiphysics-material-complete-recipe.md` |
| formulacao mista H(div) (TPZHDivApproxCreator/HDiv) | 7 | `darcy-misto-hdivcreator-complete-recipe.md` |
| condensacao estatica (TPZCondensedCompEl) | 7 | `concepts/static-condensation.md` |
| elementos de interface/DG (TPZInterfaceElement) | 7 | **nenhuma** |
| refinamento (TPZRefPatternTools/Divide) | 6 | `refinement-refpattern-complete-recipe.md` |
| hibridizacao | 5 | `concepts/hybridization.md` |
| laco no tempo | 4 | `time-newton-loop-complete-recipe.md` |
| fraturas/malha com fratura | 4 | **nenhuma** |
| laco de Newton | 3 | `time-newton-loop-complete-recipe.md` |
| MHM / submalhas (TPZSubCompMesh) | 3 | `flow-mhm-hdivconstant.md` |
| complexos (STATE=complex / CSTATE) | 3 | **nenhuma** |
| H(curl) | 2 | `hcurl-projection-complete-recipe.md` |
| solver iterativo (SetCG/SetGMRES/precondicionador) | 2 | **nenhuma** |
| geometria nao linear (blend/TPZGeoBlend/cilindro) | 2 | **nenhuma** |
| problema de autovalores (TPZEigenAnalysis/Krylov) | 1 | `metis-lapack-eigen-complete-recipe.md` |
| serializacao (TPZPersistenceManager/Write) | 1 | `code/persistence.md` |
| testes unitarios (Catch2) | 1 | **nenhuma** |

## Bibliotecas externas

| Biblioteca | Projetos | Quais | Integracao compilavel | Na wiki |
|---|---|---|---|---|
| nlohmann json | 6 | Biot, Iterative-Saddle_Point, Vugs, mixed-hybrid-stokes, subFlow, wgma | sim | sim |
| MKL/Pardiso | 5 | Biot, Iterative-Saddle_Point, mixed-hybrid-stokes, subFlow, wgma | — | sim |
| LAPACK/BLAS | 3 | Biot, mixed-hybrid-stokes, wgma | — | sim |
| Catch2 | 1 | divfreebubbles | sim | sim |
| Boost | 1 | ErrorEstimation | — | **nao** |
| log4cxx | 1 | ErrorEstimation | — | sim |
| CGAL | 1 | ErrorEstimation | — | **nao** |
| MUMPS | 1 | subFlow | — | sim |
| METIS | 1 | wgma | sim | sim |
| PETSc | 1 | wgma | — | **nao** |
| SLEPc | 1 | wgma | — | **nao** |

## 10 perguntas de uso real (`evals/casos_uso_real.py`)

Escritas a partir dos padroes acima, reformuladas no jeito de aluno (5 em portugues), antes de
ver qualquer resposta; checks conferidos no fonte do NeoPZ. E conjunto de medida: nada foi
ajustado a partir dele. Rodada unica com o modelo Fast (`nemotron-3.5-super`), `--executar`,
respostas em `uso_real_respostas.json`. Checks: 24/27. Nota pela rubrica (`rubrica.md`):

| Caso | Idioma | Tipo | Nota | Comentario |
|---|---|---|---|---|
| u_material_nulo_interface | pt | teoria | 2.5 | Indica `TPZNullMaterial`, que e o material das malhas atomicas; na malha multifisica o certo e `TPZNullMaterialCS` (ou `TPZLagrangeMultiplierCS` quando a interface acopla fluxo e pressao). E a regra semantica "BuildMultiphysicsSpace, nao AutoBuild" disparou num trecho sem `AutoBuild`: aviso falso na resposta |
| u_geoelbc_lados | en | snippet | 2.0 | Nao usa `TPZGeoElBC`; cria os elementos com `CreateGeoElement` e chama metodos com nome errado; nao compilou em 3 tentativas |
| u_gmres_precond_antigo | pt | snippet | 2.0 | Afirma que `BuildPreconditioner` foi removido (existe, com `Precond::BlockJacobi`); monta um `TPZBlockDiagonal` que nunca recebe valores, entao o precondicionador nao funciona. Compila |
| u_condensacao_mista | en | snippet | 3.5 | `GroupElements` + `CreatedCondensedElements` existe e compila; nao cita o caminho usual (`TPZHDivApproxCreator::SetShouldCondense(true)` ou `CondenseElements`) e a justificativa do `KeepOneLagrangian` e vaga |
| u_solucao_analitica_laplace | pt | programa | 4.5 | Compila e roda; erro L2 7.9e-2, 2.1e-2, 5.4e-3 (taxa 2, a esperada para p=1). So a coluna sai grudada |
| u_timer | en | teoria | 4.5 | `TPZSimpleTimer`, `ReturnTimeDouble()` em ms e o `alwaysPrint`: tudo confere |
| u_element_group | pt | teoria | 3.5 | Definicao certa, mas nao diz o uso real (agrupar o elemento com seus vizinhos de interface antes de condensar com `TPZCondensedCompEl`) e o exemplo e artificial |
| u_vizinhos_compelside | pt | snippet | 4.0 | Laco por `TPZGeoElSide::Neighbour` correto; nao comenta nos pendurados nem `TPZCompElSide::EqualLevelCompElementList` |
| u_cmake_mkl_condicional | en | snippet | 4.5 | `PZ_USING_MKL` com fallback skyline, igual a receita nova. Diz que o header so existe com MKL (ele e instalado sempre) |
| u_darcy_misto_vtk | en | programa | 2.5 | Compila, roda e grava o VTK, mas a fisica esta errada: ids de contorno na ordem errada (`CreateGeoMeshOnGrid` usa baixo, direita, cima, esquerda: a pressao 1 cai embaixo) e "sem fluxo" deixado sem elemento de contorno, o que na formulacao mista impoe p = 0, nao fluxo zero |

Media **3.35**. Portugues 3.30 (5), ingles 3.40 (5). Programas: 2/2 compilaram e rodaram, um com
resultado fisico errado. Teoria 3.50, snippet 3.20, programa 3.50.

## O que falta, em ordem de ganho

1. **Materiais nulos e multiplicadores** (`TPZNullMaterial`/`TPZNullMaterialCS`/`TPZLagrangeMultiplierCS`) e
   **`TPZGeoElBC`**: usados em quase todos os projetos de misto, sem card; viraram as duas piores respostas.
2. **Precondicionadores e solvers iterativos**: `BuildPreconditioner(Precond::...)`, `SetGMRES`/`SetCG`.
   Sem receita, e o modelo inventa que a API foi removida.
3. **Condicoes de contorno na formulacao mista**: "sem fluxo" exige elemento de contorno com Neumann;
   a omissao vira pressao zero. Vale uma regra semantica ou um paragrafo na receita de Darcy misto.
4. **Condensacao e grupos de elementos** (`TPZElementGroup`, `TPZCondensedCompEl`, `CondenseElements`):
   so ha pagina de conceito.
5. **Elementos de interface/DG** (7 projetos) e **fraturas** (4): nenhuma receita.
6. Falso positivo da regra "Mixed Darcy - Multiphysics Mesh": ela exige `BuildMultiphysicsSpace` sempre que
   `TPZMultiphysicsCompMesh` aparece, ate so no `#include` de um trecho que apenas insere um material.
   Nao mexi nela aqui porque este conjunto e de medida; fica como proxima correcao.
