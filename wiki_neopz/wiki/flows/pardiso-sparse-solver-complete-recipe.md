# Complete recipe: Pardiso (MKL) or MUMPS as the sparse direct solver

Use this when the user asks to use Pardiso, MKL, MUMPS or "a sparse direct
solver" in a `TPZLinearAnalysis`, asks why Pardiso is not being used, or shows
code with `TPZSkylineStructMatrix` and asks if Pardiso can be used there.

## The rule: the structural matrix chooses Pardiso, not SetDirect

There is no `SetDirect(EPardiso)`. `DecomposeType` only has `ELU`, `ELUPivot`,
`ECholesky` and `ELDLt`. Pardiso is the **matrix** that the sparse structural
matrix creates when NeoPZ was built with `USING_MKL=ON`; `SetDirect` then only
says which factorization that matrix runs.

| system | structural matrix | matrix it creates with MKL | decomposition |
|---|---|---|---|
| symmetric (Poisson, elasticity, mixed Darcy) | `TPZSSpStructMatrix<STATE>` | `TPZSYsmpMatrixPardiso` | `ELDLt` (or `ECholesky` if SPD) |
| non-symmetric (convection-diffusion, Newton Jacobians) | `TPZSpStructMatrix<STATE>` | `TPZFYsmpMatrixPardiso` | `ELU` |
| symmetric, MUMPS build | `TPZSSpStructMatrixMumps<STATE>` | MUMPS | `ELDLt` |
| non-symmetric, MUMPS build | `TPZSpStructMatrixMumps<STATE>` | MUMPS | `ELU` |

With `TPZSkylineStructMatrix`, `SetDirect(ELDLt)` keeps using NeoPZ's own
skyline factorization **even when MKL is available**: switching to Pardiso
means switching the structural matrix. The macro `PZ_USING_MKL` (or
`PZ_USING_MUMPS`) comes with `NeoPZ::pz`; guard the class **and its
`#include`** with it so the same code compiles on a build without MKL.

## Step by step

1. Include `TPZSSpStructMatrix.h` (or `TPZSpStructMatrix.h`) inside
   `#if defined(PZ_USING_MKL)`.
2. Create the structural matrix from the computational mesh and pass it to
   `an.SetStructuralMatrix(strmat)`.
3. `TPZStepSolver<STATE> solver; solver.SetDirect(ELDLt);` for symmetric
   systems, `ELU` with `TPZSpStructMatrix` for non-symmetric ones.
4. `an.Assemble(); an.Solve();` as usual.

## Complete program (symmetric, portable)

```cpp
#include "pzgmesh.h"                // TPZGeoMesh
#include "TPZGeoMeshTools.h"        // TPZGeoMeshTools::CreateGeoMeshOnGrid
#include "MMeshType.h"              // MMeshType::ETriangular
#include "pzcmesh.h"                // TPZCompMesh
#include "Poisson/TPZMatPoisson.h"  // TPZMatPoisson<STATE>
#include "TPZLinearAnalysis.h"      // TPZLinearAnalysis
#include "pzskylstrmatrix.h"        // TPZSkylineStructMatrix (fallback)
#include "pzstepsolver.h"           // TPZStepSolver
#include "pzmanvector.h"            // TPZManVector
#include "pzfmatrix.h"              // TPZFMatrix
#include "pzvec.h"                  // TPZVec
#if defined(PZ_USING_MKL)
#include "TPZSSpStructMatrix.h"     // matrix is TPZSYsmpMatrixPardiso with MKL
#elif defined(PZ_USING_MUMPS)
#include "TPZSSpStructMatrixMumps.h"
#endif
#include <cmath>
#include <iostream>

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

void SolveProblem(TPZLinearAnalysis &an, TPZCompMesh *cmesh) {
#if defined(PZ_USING_MKL)
    TPZSSpStructMatrix<STATE> strmat(cmesh);       // Pardiso
    std::cout << "Sparse direct solver: Pardiso (MKL)\n";
#elif defined(PZ_USING_MUMPS)
    TPZSSpStructMatrixMumps<STATE> strmat(cmesh);  // MUMPS
    std::cout << "Sparse direct solver: MUMPS\n";
#else
    TPZSkylineStructMatrix<STATE> strmat(cmesh);   // NeoPZ skyline
    std::cout << "Sparse direct solver: none in this build, using skyline\n";
#endif
    strmat.SetNumThreads(4);
    an.SetStructuralMatrix(strmat);

    TPZStepSolver<STATE> solver;
    solver.SetDirect(ELDLt);
    an.SetSolver(solver);

    an.Assemble();
    an.Solve();
}

int main() {
    const TPZManVector<REAL, 3> minX = {0., 0., 0.};
    const TPZManVector<REAL, 3> maxX = {1., 1., 0.};
    const TPZManVector<int, 2> nDivs = {16, 16};
    const TPZManVector<int, 5> matIds = {EDomain, EBC, EBC, EBC, EBC};
    TPZGeoMesh *gmesh = TPZGeoMeshTools::CreateGeoMeshOnGrid(
        2, minX, maxX, matIds, nDivs, MMeshType::ETriangular, true);

    TPZCompMesh *cmesh = CreateCMesh(gmesh, 2);
    std::cout << "NEquations: " << cmesh->NEquations() << '\n';
    {
        TPZLinearAnalysis an(cmesh);
        SolveProblem(an, cmesh);

        // max u for -Laplace(u) = 1 on the unit square is about 0.0737
        const TPZFMatrix<STATE> &sol = an.Solution();
        STATE umax = 0.;
        for (int64_t i = 0; i < sol.Rows(); ++i) umax = std::max(umax, sol(i, 0));
        std::cout << "max coefficient of u: " << umax << '\n';
    }
    delete cmesh;
    delete gmesh;
    return 0;
}
```

- `SolveProblem` is the only part that changes between builds: Pardiso with
  MKL, MUMPS with MUMPS, NeoPZ's skyline otherwise; the program prints which
  one it used.
- `SetDirect(ELDLt)` is the same in the three branches: the decomposition
  says *what* to factorize, the structural matrix says *who* factorizes.
- The run without MKL prints `NEquations: 1089` and a maximum close to
  0.0737, the known maximum of this problem.

## Non-symmetric systems

```cpp
#if defined(PZ_USING_MKL)
#include "TPZSpStructMatrix.h"
#endif
...
#if defined(PZ_USING_MKL)
    TPZSpStructMatrix<STATE> strmat(cmesh);           // TPZFYsmpMatrixPardiso
#else
    TPZSkylineNSymStructMatrix<STATE> strmat(cmesh);  // TPZSkylineNSymStructMatrix.h
#endif
    an.SetStructuralMatrix(strmat);
    TPZStepSolver<STATE> solver;
    solver.SetDirect(ELU);                            // never ELDLt/ECholesky here
    an.SetSolver(solver);
```

The symmetric `TPZSSpStructMatrix` and `TPZSkylineStructMatrix` store only
half of the matrix: using them for a non-symmetric operator gives a wrong
system silently.

## Common mistakes

- `solver.SetDirect(ELDLt)` with `TPZSkylineStructMatrix` and expecting
  Pardiso: it is never called. Change the structural matrix.
- `TPZSSpStructMatrix` without `PZ_USING_MKL` (and without `PZ_USING_EIGEN`):
  it compiles but stops with `DebugStop` when it creates the matrix.
- Including `TPZSYSMPPardiso.h` or `TPZPardisoSolver.h` by hand: not needed,
  the structural matrix creates the Pardiso matrix and its solver.
