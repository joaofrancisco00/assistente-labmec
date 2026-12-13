# Uso real, rodada 2: cards, receitas e regras novas

Data: 2026-12-13. Modelo: Fast (o padrao do app). Uma execucao de cada conjunto, com `--executar`.
Codigo medido: commit `602a918` (antes da mudanca das suposicoes, para isolar o efeito desta parte).

## O que mudou

Escrito a partir do codigo do NeoPZ e dos padroes contados em `uso_real.md`, **sem abrir as
respostas do `uso_real`**:

- 15 cards de API novos (`TPZNullMaterial`/`CS`, `TPZLagrangeMultiplierCS`, `TPZGeoElBC`,
  `TPZElementGroup`, `TPZCondensedCompElT`, `TPZMatCombinedSpacesT`, `TPZCompElSide`,
  `TPZSimpleTimer`, `TPZAnalyticSolution`, `TLaplaceExample1`, `TPZSSpStructMatrix`,
  `TPZSkylineStructMatrix`, `TPZMatBase`, `TPZMultiphysicsInterfaceElement`) e a pagina
  `concepts/null-materials-lagrange-element-groups.md` (qual material nulo usar onde).
- Duas receitas verificadas no NeoPZ local:
  - `task_25_hybrid_mixed_lagrange`: Darcy misto hibridizado (`SetHybridType(EStandard)`),
    multiplicadores de Lagrange, condensacao estatica e contorno com `TPZGeoElBC`.
    Erro L2 da pressao 9.6e-13 contra p = 1 - x.
  - `task_26_iterative_solver`: CG e GMRES com `BuildPreconditioner(Precond::...)`. A diferenca
    para o solver direto fica abaixo de 1e-12.
- Paragrafo sobre fluxo nulo nas receitas de Darcy misto: sem elemento de contorno tipo 1, o lado
  fica com pressao zero (erro 0.30 no mesmo problema).
- Tres falsos positivos corrigidos, com testes:
  - a regra do LAPACK nao acusa mais a sobrecarga publica `(w, vetores)`;
  - a regra da malha multifisica nao dispara mais so pelo include;
  - o `#include <gmsh.h>` esquecido e inserido automaticamente.

## Notas (rubrica `rubrica.md`)

| Conjunto | Antes | Agora |
|---|---|---|
| uso_real (10) | 3.35 | **4.10** |
| integracao_ineditas (10) | 4.05 | **4.15** |
| reserva (30) | ~3.9 (r9, corrigida pela ordem dos contornos) | **3.70** |

**Ressalva.** O `uso_real` nao e mais um conjunto cego: as correcoes miraram exatamente os
padroes que ele mede (escolhidos antes, pela contagem nos projetos, e nao pelas respostas).
A melhora mostra que a lacuna existia e foi coberta; nao e uma estimativa imparcial. O
`integracao_ineditas` e a reserva continuam sem ajuste dirigido.

### uso_real: 3.35 -> 4.10

| Caso | Antes | Agora | Comentario |
|---|---|---|---|
| u_material_nulo_interface | 2.5 | 3.5 | Agora indica `TPZNullMaterialCS` e diz que o criador o insere sozinho; para "segurar o multiplicador entre fluxo e pressao" o mais preciso seria `TPZLagrangeMultiplierCS`. Sem o aviso falso da regra multifisica |
| u_geoelbc_lados | 2.0 | 3.0 | Compila, mas ainda cria os elementos com `CreateGeoElement` em vez de `TPZGeoElBC` e nao testa se o lado tem vizinho |
| u_gmres_precond_antigo | 2.0 | 5.0 | `Precond::BlockJacobi` depois do `Assemble`, `SetGMRES` sobre a matriz montada: igual a receita nova |
| u_condensacao_mista | 3.5 | 3.0 | `CreatedCondensedElements` sem agrupar antes; nao cita `SetShouldCondense`; termina com duvida |
| u_solucao_analitica_laplace | 4.5 | 4.5 | Roda; `err[1]` e de fato o L2 no `TPZMatPoisson` |
| u_timer | 4.5 | 4.5 | Igual |
| u_element_group | 3.5 | 4.0 | Agora explica o uso real (grupo + `TPZCondensedCompEl` pelo criador); exemplo ainda artificial |
| u_vizinhos_compelside | 4.0 | 4.0 | Igual |
| u_cmake_mkl_condicional | 4.5 | 4.5 | Igual |
| u_darcy_misto_vtk | 2.5 | 5.0 | Contorno com `TPZGeoElBC` pelo centro do lado e fluxo nulo como tipo 1: fisica certa, roda |

### integracao_ineditas: 4.05 -> 4.15

| Caso | Antes | Agora | Comentario |
|---|---|---|---|
| i_gmsh_physical_groups | 3.0 | 2.5 | Pos `#include "gmsh.h"` dentro de um `#ifdef HAVE_GMSH` no meio da funcao: compila, mas o Gmsh nunca roda e o `.msh` nao existe. A correcao do include nao age porque o include esta la |
| i_eigen_autovalores_densos | 4.5 | 4.5 | Igual, sem a frase de duvida |
| i_lapack_autovetores | 2.5 | 4.0 | `CSTATE` certo e sem o aviso falso do LAPACK |
| i_mumps_nao_simetrico | 4.5 | 4.0 | Frase de duvida desnecessaria sobre `SetStructuralMatrix` |
| i_pyvista_serie_tempo | 4.0 | 4.5 | Ordena os passos pelo numero |
| demais 5 | | igual | |

### reserva: ~3.9 -> 3.70

| Caso | r9 (exec. 1/2) | Agora | Comentario |
|---|---|---|---|
| r_gmres_jacobi | 2.5/2.5 | 4.0 | `Precond::Jacobi` + GMRES, roda (justifica a matriz nao simetrica sem motivo) |
| r_integral_solucao | 3.0/3.5 | 1.5 | Metodos inventados (`CreateIntRule`, `Order`) e malha vazia |
| r_area_por_elemento | 3.5/3.0 | 2.0 | `TPZGeoEl::Area` nao existe |
| r_threads | 3.0/3.0 | 2.0 | Nao compila; nunca liga a matriz estrutural a analise |
| r_valor_no_ponto | 5.0/5.0 | 3.0 | Nao compilou |
| r_delete_ordem | 5.0/3.5 | 3.0 | Explicacao invertida (culpa apagar a cmesh primeiro), embora o codigo final esteja certo |
| r_geoel_compel | 3.0/2.5 | 2.5 | Diz que elemento de contorno nao tem `TPZCompEl` |
| r_refinou_depois | 4.5/5.0 | 3.5 | `main` inteiro comentado |
| r_trap_abaqus | 4.0/4.0 | 3.0 | Sem alternativa real (converter para `.msh` e usar `TPZGmshReader`) |
| r_imprimir_rigidez | 4.0/4.0 | 3.0 | Cabecalho Matrix Market invalido |
| r_viga_gravidade | 4.5/2.5 | 2.0 | Travou na execucao; engasta todos os lados |
| r_poisson_retangulo | 5.0/5.0 (antes da correcao) | 2.5 | Ordem dos contornos errada: o Dirichlet cai embaixo |
| demais 18 | | igual ou +-0.5 | |

As quedas sao das respostas que a mudanca nao toca: metodos inventados e codigo que nao compila
em perguntas pequenas. A rodada 9 ja tinha variacao de ate 2 pontos no mesmo caso entre
execucoes. O que a mudanca atacou subiu (`r_gmres_jacobi`).

## Achado: a ordem dos contornos do `CreateGeoMeshOnGrid`

O Fast ainda escreve `matIds = {dominio, Left, Right, Bottom, Top}`. O NeoPZ cria os contornos 2D
na ordem baixo, direita, cima, esquerda, entao a condicao cai no lado errado e nada acusa. Isso
apareceu em `r_poisson_retangulo`, `r_viga_gravidade` e no pedido vago de Darcy em H1
(`avaliacao_suposicoes.md`). Entrou uma regra semantica: ela so dispara quando um id com nome
de lado esta na posicao de outro lado, e nao da falso positivo em nenhuma receita ou wiki. Com
ela, os tres casos foram rodados de novo: a tentativa 1 cai na regra, a 2 sai na ordem certa, e
os tres compilam e rodam (`reserva_ordem_contorno_respostas.json`,
`suposicoes_depois_ordem_respostas.json`). As notas da tabela acima sao de antes da regra.

## Arquivos

- Respostas: `uso_real_2_respostas.json`, `integracao_ineditas_2_respostas.json`,
  `reserva_uso_real_2_respostas.json`
- Reexecucao com a regra de contorno: `reserva_ordem_contorno_respostas.json`
