# Complete recipe: iterative solvers (CG, GMRES) with a preconditioner

Use this when the user asks for an iterative solver, CG, GMRES, Jacobi,
block Jacobi, `BuildPreconditioner`, `Precond::`, `SetCG`, `SetGMRES`, or
shows old code with `TPZAnalysis::EBlockJacobi` (the old enum, which no
longer compiles).

## The API

| step | call | notes |
|---|---|---|
| preconditioner | `TPZMatrixSolver<STATE> *precond = an.BuildPreconditioner<STATE>(Precond::BlockJacobi, overlap)` | `namespace Precond { enum Type { Jacobi, BlockJacobi, Element, NodeCentered }; }` in `TPZAnalysis.h`. It reads the solver's matrix: call it **after** `an.Assemble()` |
| CG (symmetric positive definite only) | `step.SetCG(maxIter, *precond, tol, fromCurrent)` | |
| GMRES (any matrix, also non-symmetric or indefinite) | `step.SetGMRES(maxIter, numVectors, *precond, tol, fromCurrent)` | |
| Jacobi / SSOR as the solver itself | `step.SetJacobi(maxIter, tol, fromCurrent)`, `step.SetSSOR(maxIter, overrelax, tol, fromCurrent)` | |

The iterative `TPZStepSolver` must work on the **assembled** matrix: build
it with `TPZStepSolver<STATE> iterative(an.MatrixSolver<STATE>().Matrix())`
and give it to the analysis with `an.SetSolver(iterative)` (which copies the
solver and its preconditioner). Choose CG only for symmetric positive
definite systems (Poisson, elasticity); for mixed (saddle point) or
non-symmetric systems use GMRES, with a non-symmetric structural matrix
(`TPZSkylineNSymStructMatrix`, `TPZSpStructMatrix`) when the operator is
not symmetric.

## Step by step

1. Structural matrix as usual (`TPZSkylineStructMatrix` here).
2. A `TPZStepSolver` must be set before `Assemble()` so that the matrix is created.
3. `an.Assemble()`.
4. `BuildPreconditioner<STATE>(Precond::Jacobi or Precond::BlockJacobi, false)`.
5. Iterative solver on `an.MatrixSolver<STATE>().Matrix()` with `SetCG` or
   `SetGMRES`, `an.SetSolver(...)`, then `an.Solve()` (no new `Assemble`).

## Complete program (CG and GMRES compared with the direct solver)

```cpp
#include "pzgmesh.h"                // TPZGeoMesh
#include "TPZGeoMeshTools.h"        // TPZGeoMeshTools::CreateGeoMeshOnGrid
#include "MMeshType.h"              // MMeshType::ETriangular
#include "pzcmesh.h"                // TPZCompMesh
#include "Poisson/TPZMatPoisson.h"  // TPZMatPoisson<STATE>
#include "TPZLinearAnalysis.h"      // TPZLinearAnalysis, Precond::Type
#include "pzskylstrmatrix.h"        // TPZSkylineStructMatrix
#include "pzstepsolver.h"           // TPZStepSolver: SetDirect, SetCG, SetGMRES
#include "pzmanvector.h"            // TPZManVector
#include "pzfmatrix.h"              // TPZFMatrix
#include "pzvec.h"                  // TPZVec
#include <iostream>
#include <sstream>
#include <string>

enum EMatid { ENone, EDomain, EBC };

TPZCompMesh *CreateCMesh(TPZGeoMesh *gmesh, int pOrder) {
    constexpr int dim{2};
    auto *cmesh = new TPZCompMesh(gmesh);
    cmesh->SetDimModel(dim);
    cmesh->SetDefaultOrder(pOrder);
    cmesh->SetAllCreateFunctionsContinuous();
    auto *mat = new TPZMatPoisson<STATE>(EDomain, dim);
    mat->SetForcingFunction(
        [](const TPZVec<REAL> &, TPZVec<STATE> &f) { f[0] = 1.; }, pOrder);
    cmesh->InsertMaterialObject(mat);
    TPZFMatrix<STATE> val1(1, 1, 0.);
    TPZManVector<STATE, 1> val2 = {0.};
    cmesh->InsertMaterialObject(mat->CreateBC(mat, EBC, 0, val1, val2));
    cmesh->AutoBuild();
    return cmesh;
}

// Direct solution, to compare with the iterative ones
TPZFMatrix<STATE> SolveDirect(TPZCompMesh *cmesh) {
    // ENone: every analysis keeps the same equation numbering, so the
    // solution vectors can be compared entry by entry
    TPZLinearAnalysis an(cmesh, RenumType::ENone);
    TPZSkylineStructMatrix<STATE> strmat(cmesh);
    an.SetStructuralMatrix(strmat);
    TPZStepSolver<STATE> direct;
    direct.SetDirect(ELDLt);
    an.SetSolver(direct);
    an.Assemble();
    an.Solve();
    return an.Solution();
}

// precondType: Precond::Jacobi or Precond::BlockJacobi; useGMRES: GMRES or CG
TPZFMatrix<STATE> SolveIterative(TPZCompMesh *cmesh, Precond::Type precondType,
                                 bool useGMRES) {
    // ENone: every analysis keeps the same equation numbering, so the
    // solution vectors can be compared entry by entry
    TPZLinearAnalysis an(cmesh, RenumType::ENone);
    TPZSkylineStructMatrix<STATE> strmat(cmesh);
    strmat.SetNumThreads(4);
    an.SetStructuralMatrix(strmat);

    // 1. A solver must exist before Assemble so that the matrix is created
    TPZStepSolver<STATE> step;
    an.SetSolver(step);
    an.Assemble();

    // 2. The preconditioner is built from the assembled matrix
    TPZMatrixSolver<STATE> *precond =
        an.BuildPreconditioner<STATE>(precondType, /*overlap=*/false);

    // 3. Iterative solver on the same matrix, preconditioned
    TPZStepSolver<STATE> iterative(an.MatrixSolver<STATE>().Matrix());
    constexpr int64_t maxIter{1000};
    constexpr REAL tol{1.e-12};
    if (useGMRES) {
        iterative.SetGMRES(maxIter, /*numvectors=*/50, *precond, tol, /*FromCurrent=*/0);
    } else {
        iterative.SetCG(maxIter, *precond, tol, /*FromCurrent=*/0);  // SPD only
    }
    an.SetSolver(iterative);   // SetSolver copies the solver (and the preconditioner)
    delete precond;
    an.Solve();
    return an.Solution();
}

int main() {
    const TPZManVector<REAL, 3> minX = {0., 0., 0.};
    const TPZManVector<REAL, 3> maxX = {1., 1., 0.};
    const TPZManVector<int, 2> nDivs = {16, 16};
    const TPZManVector<int, 5> matIds = {EDomain, EBC, EBC, EBC, EBC};
    TPZGeoMesh *gmesh = TPZGeoMeshTools::CreateGeoMeshOnGrid(
        2, minX, maxX, matIds, nDivs, MMeshType::ETriangular, true);
    TPZCompMesh *cmesh = CreateCMesh(gmesh, 2);
    const TPZFMatrix<STATE> uDirect = SolveDirect(cmesh);
    struct Case { std::string name; Precond::Type type; bool gmres; };
    std::ostringstream report;
    report << "NEquations: " << cmesh->NEquations() << '\n';
    for (const Case &c : {Case{"CG + Jacobi", Precond::Jacobi, false},
                          Case{"CG + BlockJacobi", Precond::BlockJacobi, false},
                          Case{"GMRES + BlockJacobi", Precond::BlockJacobi, true}}) {
        TPZFMatrix<STATE> diff = SolveIterative(cmesh, c.type, c.gmres);
        diff -= uDirect;
        report << c.name << ": |u_iter - u_direct| = " << Norm(diff) << '\n';
    }
    std::cout << report.str();   // the iterative solvers print their residuals before
    delete cmesh;
    delete gmesh;
    return 0;
}
```

Output of the verified run (16x16 triangles, p = 2; the solvers also
print their residual history):

```
NEquations: 1089
CG + Jacobi: |u_iter - u_direct| = 1.41296e-15
CG + BlockJacobi: |u_iter - u_direct| = 9.01462e-16
GMRES + BlockJacobi: |u_iter - u_direct| = 3.00541e-13
```

GMRES with block Jacobi converges in 68 iterations here.

## Common mistakes

- `TPZAnalysis::EBlockJacobi`: old enum, does not compile. Use
  `Precond::BlockJacobi` (or `Precond::Jacobi`).
- Calling `BuildPreconditioner` before `Assemble()`: there is no matrix yet
  (it prints "called with uninitialized stiffness matrix").
- Creating a `TPZBlockDiagonal` by hand and never filling it: the
  preconditioner is empty. `BuildPreconditioner` fills it from the matrix.
- Comparing solution vectors of two `TPZLinearAnalysis` objects created
  with the default renumbering: each analysis renumbers the mesh again, so
  the equation order changes. Use `RenumType::ENone` (as here) or compare
  post-processed values.
- CG on a saddle-point (mixed) or non-symmetric system: use GMRES.
