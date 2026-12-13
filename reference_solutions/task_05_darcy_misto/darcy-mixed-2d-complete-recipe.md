# Complete recipe: 2D Darcy in the mixed formulation (manual 3-mesh H(div) + L2 wiring)

Explicit three-mesh wiring for the Darcy equation in the mixed formulation — flux
and pressure as simultaneous unknowns. (Note: in 2025–2026 LabMeC research codes,
`TPZHDivApproxCreator` is the concise primary default that automates these three
meshes; use this manual 3-mesh form when explicit control over the atomic
`TPZNullMaterial` flux/pressure meshes and `BuildMultiphysicsSpace` is requested.)
Pattern extracted from `UnitTest_PZ/TestHDivCollapsed` and `TPZMultiphysicsCompMesh.h`.

## The central idea: THREE computational meshes

The mixed formulation does **not** use a single `TPZCompMesh` with
`SetAllCreateFunctionsContinuous()` (that is H1!). There are three meshes:

1. **Atomic FLUX mesh** — **H(div)** space
   (`SetAllCreateFunctionsHDiv()`). Material: `TPZNullMaterial<>` (space
   marker, no physics). The **boundary needs a `TPZNullMaterial` here**
   (dimension `dim-1`): that is where the normal-flux degrees of freedom live.
2. **Atomic PRESSURE mesh** — **L2** space:
   `SetAllCreateFunctionsContinuous()` +
   `ApproxSpace().CreateDisconnectedElements(true)`. Material:
   `TPZNullMaterial<>`. **No boundary condition.** After `AutoBuild`,
   mark every connect with `SetLagrangeMultiplier(1)`.
3. **MULTIPHYSICS mesh** (`TPZMultiphysicsCompMesh`) — this is where the
   real material (`TPZMixedDarcyFlow`) and the boundary conditions live.
   It is **mandatory** to call `SetAllCreateFunctionsMultiphysicElem()` before
   building (without it: `DebugStop` inside NeoPZ — found by running
   this recipe). Instead of `AutoBuild()`, call
   `BuildMultiphysicsSpace(active, meshes)` with `meshes = {flux, pressure}`
   (flux **first**) and `active = {1, 1}`.

Before creating each mesh: `gmesh->ResetReference();`

## Material and boundary

- **Class**: `TPZMixedDarcyFlow` — include `"DarcyFlow/TPZMixedDarcyFlow.h"`
  (with the family prefix; the basename alone does not compile).
  Constructor: `TPZMixedDarcyFlow(int id, int dim)`.
- **Permeability**: `SetConstantPermeability(STATE k)`.
- **Source term**: `SetForcingFunction(lambda, pOrder)` (std::function).
- **Boundary in the mixed formulation**: `type 0` imposes **pressure**;
  `type 1` imposes **normal flux** (different roles than in H1!).
- The old name `TPZMixedPoisson` is legacy — use `TPZMixedDarcyFlow`.

## Solver — classic pitfall

The mixed system is a **saddle point (indefinite)** problem: `ECholesky` fails.
Use `solver.SetDirect(ELDLt)` (or `ELU`).

## Post-processing

`TPZVTKGenerator(cmesh, fields, plotfile, vtkRes)` + `vtk.Do()` — pass the
**multiphysics** `cmesh`. Real `TPZMixedDarcyFlow` names (see
`VariableIndex`): `"Pressure"` (scalar), `"Flux"` (vector), `"DivFlux"`
(scalar). `"Solution"` / `"Derivative"` do not exist here.
`DefineGraphMesh`/`PostProcess` is the legacy path.

## Complete code (compilable)

```cpp
#include "pzgmesh.h"                  // TPZGeoMesh
#include "TPZGeoMeshTools.h"          // TPZGeoMeshTools::CreateGeoMeshOnGrid
#include "MMeshType.h"                // MMeshType::EQuadrilateral
#include "TPZVTKGeoMesh.h"            // TPZVTKGeoMesh::PrintGMeshVTK
#include "pzcmesh.h"                  // TPZCompMesh
#include "TPZMultiphysicsCompMesh.h"  // TPZMultiphysicsCompMesh
#include "TPZNullMaterial.h"          // TPZNullMaterial (atomic meshes)
#include "DarcyFlow/TPZMixedDarcyFlow.h"  // TPZMixedDarcyFlow (current API — family prefix!)
#include "TPZLinearAnalysis.h"        // TPZLinearAnalysis
#include "TPZSSpStructMatrix.h"       // TPZSSpStructMatrix (symmetric sparse / MKL Pardiso)
#include "pzskylstrmatrix.h"          // TPZSkylineStructMatrix (portable fallback)
#include "pzstepsolver.h"             // TPZStepSolver
#include "pzmanvector.h"              // TPZManVector
#include "pzfmatrix.h"                // TPZFMatrix
#include "pzvec.h"                    // TPZVec
#include "TPZVTKGenerator.h"          // TPZVTKGenerator (post-processing to .vtk)
#include <fstream>
#include <iostream>
#include <string>

enum EMatid { ENone, EDomain, EBC };   // material ids: 0 is never used
constexpr int dim{2};
constexpr int nThreads{4};             // number of threads for assembly and post-processing

TPZGeoMesh *CreateGMesh(int nDiv);
TPZCompMesh *CreateFluxMesh(TPZGeoMesh *gmesh, int pOrder);
TPZCompMesh *CreatePressureMesh(TPZGeoMesh *gmesh, int pOrder);
TPZMultiphysicsCompMesh *CreateMultiphysicsMesh(
    TPZGeoMesh *gmesh, TPZCompMesh *flux, TPZCompMesh *pressure, int pOrder);
void SolveProblem(TPZLinearAnalysis &an, TPZCompMesh *cmesh);
void PrintResults(TPZCompMesh *cmesh, const std::string &plotfile);

int main() {
    constexpr int pOrder{1};
    TPZGeoMesh *gmesh = CreateGMesh(8);
    {
        std::ofstream out("gmesh.vtk");
        TPZVTKGeoMesh::PrintGMeshVTK(gmesh, out);
    }
    TPZCompMesh *cmeshFlux = CreateFluxMesh(gmesh, pOrder);
    TPZCompMesh *cmeshPressure = CreatePressureMesh(gmesh, pOrder);
    TPZMultiphysicsCompMesh *cmesh =
        CreateMultiphysicsMesh(gmesh, cmeshFlux, cmeshPressure, pOrder);
    std::cout << "NEquations: " << cmesh->NEquations() << std::endl;

    TPZLinearAnalysis an(cmesh);
    SolveProblem(an, cmesh);
    PrintResults(cmesh, "darcy_mixed2d");

    delete cmesh;
    delete cmeshFlux;
    delete cmeshPressure;
    delete gmesh;
    return 0;
}

// ── Geometric mesh ────────────────────────────────────────────────────────
TPZGeoMesh *CreateGMesh(int nDiv) {
    // minX/maxX ALWAYS have 3 coordinates, even in 2D
    const TPZManVector<REAL, 3> minX = {0., 0., 0.};
    const TPZManVector<REAL, 3> maxX = {1., 1., 0.};
    const TPZManVector<int, 2> nDivs = {nDiv, nDiv};  // size = dim

    // matIds needs dim*2 + 1 ids with createBoundEls=true (5 in 2D)
    const TPZManVector<int, 5> matIds = {EDomain, EBC, EBC, EBC, EBC};

    return TPZGeoMeshTools::CreateGeoMeshOnGrid(
        dim, minX, maxX, matIds, nDivs, MMeshType::EQuadrilateral,
        /*createBoundEls=*/true);
}

// ── Atomic FLUX mesh: H(div) space — the boundary HAS a material here ─────
TPZCompMesh *CreateFluxMesh(TPZGeoMesh *gmesh, int pOrder) {
    gmesh->ResetReference();
    auto *cmesh = new TPZCompMesh(gmesh);
    cmesh->SetDimModel(dim);
    constexpr int nstate{1};
    cmesh->InsertMaterialObject(new TPZNullMaterial<>(EDomain, dim, nstate));
    cmesh->InsertMaterialObject(new TPZNullMaterial<>(EBC, dim - 1, nstate));
    cmesh->SetAllCreateFunctionsHDiv();
    cmesh->SetDefaultOrder(pOrder);
    cmesh->AutoBuild();
    return cmesh;
}

// ── Atomic PRESSURE mesh: L2 space, no boundary, connects = multiplier ────
TPZCompMesh *CreatePressureMesh(TPZGeoMesh *gmesh, int pOrder) {
    gmesh->ResetReference();
    auto *cmesh = new TPZCompMesh(gmesh);
    cmesh->SetDimModel(dim);
    cmesh->SetDefaultOrder(pOrder);
    constexpr int nstate{1};
    cmesh->InsertMaterialObject(new TPZNullMaterial<>(EDomain, dim, nstate));
    cmesh->SetAllCreateFunctionsContinuous();
    cmesh->ApproxSpace().CreateDisconnectedElements(true);  // L2
    cmesh->AutoBuild();
    for (int64_t i = 0; i < cmesh->NConnects(); i++) {
        cmesh->ConnectVec()[i].SetLagrangeMultiplier(1);
    }
    return cmesh;
}

// ── Multiphysics mesh: physics and boundary live here ─────────────────────
TPZMultiphysicsCompMesh *CreateMultiphysicsMesh(
    TPZGeoMesh *gmesh, TPZCompMesh *flux, TPZCompMesh *pressure, int pOrder) {
    gmesh->ResetReference();
    auto *cmesh = new TPZMultiphysicsCompMesh(gmesh);
    cmesh->SetDimModel(dim);
    cmesh->SetDefaultOrder(pOrder);

    auto *mat = new TPZMixedDarcyFlow(EDomain, dim);
    mat->SetConstantPermeability(1.);
    mat->SetForcingFunction(
        [](const TPZVec<REAL> &loc, TPZVec<STATE> &result) {
            result[0] = 1.;  // f = 1
        },
        pOrder);
    cmesh->InsertMaterialObject(mat);

    // In the mixed formulation type 0 imposes PRESSURE
    TPZFMatrix<STATE> val1(1, 1, 0.);
    TPZManVector<STATE, 1> val2 = {0.};
    auto *bnd = mat->CreateBC(mat, EBC, 0, val1, val2);  // pressure = 0
    cmesh->InsertMaterialObject(bnd);

    // Multiphysics style BEFORE building — without it: DebugStop
    cmesh->SetAllCreateFunctionsMultiphysicElem();

    TPZManVector<TPZCompMesh *, 2> meshes = {flux, pressure};  // flux first!
    TPZManVector<int, 2> active = {1, 1};
    cmesh->BuildMultiphysicsSpace(active, meshes);
    return cmesh;
}

// ── Assemble and solve ────────────────────────────────────────────────────
void SolveProblem(TPZLinearAnalysis &an, TPZCompMesh *cmesh) {
#ifdef PZ_USING_MKL
    TPZSSpStructMatrix<STATE> strmat(cmesh);
#else
    TPZSkylineStructMatrix<STATE> strmat(cmesh);
#endif
    strmat.SetNumThreads(nThreads);
    an.SetStructuralMatrix(strmat);
    TPZStepSolver<STATE> solver;
    solver.SetDirect(ELDLt);  // saddle point — NEVER ECholesky
    an.SetSolver(solver);
    an.Assemble();  // Solve does NOT assemble
    an.Solve();
}

// ── Post-processing (VTK for Paraview) — real TPZMixedDarcyFlow names ─────
void PrintResults(TPZCompMesh *cmesh, const std::string &plotfile) {
    constexpr int vtkRes{1};
    TPZVec<std::string> fields = {"Pressure", "Flux", "DivFlux"};
    auto vtk = TPZVTKGenerator(cmesh, fields, plotfile, vtkRes);
    vtk.SetNThreads(nThreads);
    vtk.Do();  // writes <plotfile>.0.vtk
}
```

## Common mistakes

- **Using a single mesh with `SetAllCreateFunctionsContinuous()`** — that is H1,
  not the mixed formulation. Mixed = 3 meshes (H(div) flux, L2 pressure,
  multiphysics).
- **`TPZHybridDarcyFlow` instead of `TPZMixedDarcyFlow`** — hybrid is another
  formulation; for classic flux+pressure, use `TPZMixedDarcyFlow`.
- **`TPZFlowCompMesh`** — this is a mesh for CFD (compressible flow), nothing to
  do with Darcy.
- **`ECholesky` in the solver** — the mixed system is indefinite; use `ELDLt`.
- **Forgetting the boundary `TPZNullMaterial` in the flux mesh** — without it
  there are no flux degrees of freedom on the boundary and the boundary condition does not work.
- **Forgetting `SetLagrangeMultiplier(1)` on the pressure connects** — the
  assembly/condensation order is wrong.
- **Forgetting `gmesh->ResetReference()`** before creating each mesh — the
  computational elements point to the wrong mesh.
- **Calling `AutoBuild()` on the multiphysics mesh** — what builds it is
  `BuildMultiphysicsSpace(active, meshes)`.
- **Forgetting `SetAllCreateFunctionsMultiphysicElem()` before
  `BuildMultiphysicsSpace`** — immediate `DebugStop` inside NeoPZ.
- **`DefineGraphMesh`/`PostProcess`** — legacy path: use `TPZVTKGenerator`
  on the multiphysics mesh, with the real names `"Pressure"`, `"Flux"`, `"DivFlux"`.
- **`#include "TPZMixedDarcyFlow.h"` without the `DarcyFlow/` prefix** — does not compile.
- **`TPZMixedPoisson`** — legacy; use `TPZMixedDarcyFlow`.

## Boundary conditions: no-flow needs a boundary element

In the mixed formulation type 0 imposes the pressure and type 1 the normal
flux. No-flow is a **type-1 condition with value 0 on boundary elements**:
a boundary side left without a boundary element behaves as pressure = 0,
not as no-flow (verified in `flows/hybrid-mixed-lagrange-condensation-complete-recipe.md`:
the L2 pressure error goes from 1e-12 to 0.30). With
`CreateGeoMeshOnGrid(..., createBoundEls=true)` the 2D boundary ids come in
the order bottom, right, top, left: `matIds = {domain, bottom, right, top, left}`.
