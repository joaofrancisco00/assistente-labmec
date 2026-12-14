# Avaliacao: metodos inventados (elasticidade e perguntas pequenas)

Data: 2026-12-14. Modelo Fast, `--executar`, uma rodada por conjunto. As
correcoes vieram do fonte do NeoPZ. As respostas dos conjuntos de medida foram
lidas so para dar nota.

## O que mudou

**Commit 391bb00**
- Notas nos cards de TPZElasticity2D/3D: construtor com E, nu e forca de corpo,
  e os tipos de contorno 0-6 com os tamanhos de val1/val2.
- Notas nos cards de TPZGeoEl (Volume, SideArea) e TPZCompMesh (Integrate,
  IntegrateSolution).
- Pagina `concepts/elasticity-setup-and-mesh-queries`.
- Receita da viga engastada e da placa (task_27), compilada e rodada. A ponta da
  viga deu 4,023, contra 4,0 de Euler-Bernoulli e 4,031 de Timoshenko; a placa
  bate com a solucao exata.
- Regra contra os setters inventados da elasticidade.
- Da pasta principal: regra do LAPACK com matriz skyline/esparsa e notas de
  TPZGmshReader, TPZKrylovEigenSolver e TPZEigenAnalysis.

**Depois da primeira medicao** (que mostrou que a busca nao achava as notas novas)
- Intencoes na busca:
  - area/volume de elemento → TPZGeoEl;
  - integral da solucao → TPZCompMesh;
  - threads/paralelo → TPZSkylineStructMatrix (com nota nova de threads no card);
  - viga/cantilever/modulo de Young → elasticidade;
  - "Poisson ratio" deixou de puxar o TPZMatPoisson.
- Calor/temperatura: a busca nao trazia nada. Agora puxa o TPZMatPoisson e
  ganha uma expansao na consulta, que vai so para a busca e nao entra no prompt.
- Nota e regra para os setters de condutividade inventados no TPZMatPoisson
  (SetParameters, SetConductivity...).
- Correcoes no corretor automatico:
  - a qualificacao de namespace estragava o `#include "TPZGeoLinear.h"`
    (virava `"pzgeom::TPZGeoLinear.h"`) e o retry repetia o erro;
  - headers do NeoPZ antigo (`pzanalysis.h`, `pzstrmatrix.h`, `pzbndcond.h`,
    `pzmaterial.h`) agora sao trocados pelos atuais.

## Resultado

| Conjunto | Antes | Agora |
|---|---|---|
| Pedidos vagos (5) que rodam | 3 | **5** (viga e placa aquecida: 2 de 2 rodadas cada) |
| uso_real (10) | 4.10 | 4.10 |
| reserva (30) | 3.70 | **4.22** |
| checks automaticos da reserva | 74/83 | 87/93 |

Casos-alvo da reserva:

| Caso | Antes | Agora | Comentario |
|---|---|---|---|
| r_area_por_elemento | 2.0 | 4.0 | `gel->Volume()`; pula o contorno por id negativo, quando o certo e pela dimensao |
| r_integral_solucao | 1.5 | 5.0 | `cmesh->Integrate("Solution", matids)` |
| r_threads | 2.0 | 4.5 | `SetNumThreads` na matriz estrutural, que vai para a analise |
| r_valor_no_ponto | 3.0 | 3.5 | `FindElement` certo, mas recebe `x` como const e nao compila |
| r_viga_gravidade | 2.0 | 4.5 | Construtor completo com `fy = -rho*g`, engaste so na esquerda, roda |

Ainda fracos na reserva:
- r_trap_abaqus (3.0): cita `TPZGMSHReadMesh` em vez de `TPZGmshReader`.
- r_vetor_solucao (3.0): erro de digitacao `int64_neq`.
- r_multifisica_vs_cmesh (3.5): mistura `BuildMultiphysicsSpace` com `AddElements`.
- r_erro_link (3.5): nome de biblioteca chutado, sem CMake.

No uso_real nada piorou. u_geoelbc_lados segue fraco (2.5): lado fixo, sem
`TPZGeoElBC`.

Respostas: `metodos_inventados_{suposicoes,uso_real,reserva}_respostas.json`.
