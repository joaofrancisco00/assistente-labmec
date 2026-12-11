# Complete recipe: METIS renumbering, MKL/Eigen/MUMPS solvers and LAPACK eigenvalues (portable)

How to use NeoPZ's **optional external packages** in code that compiles and
runs on any installation. Use this when the user asks for METIS, `EMetis`,
Pardiso/MKL, Eigen as sparse solver (`USING_EIGEN`, `TPZEigenSparseMatrix`), MUMPS, LAPACK, eigenvalues/eigenvectors, `TPZLapackEigenSolver`
or `TPZEigenAnalysis`.

**Eigen3 ≠ eigenvalues.** `USING_EIGEN` / `PZ_USING_EIGEN` only enables
`TPZEigenSparseMatrix` (the sparse matrix behind `TPZSSpStructMatrix` without
MKL). `TPZEigenAnalysis`, `TPZLapackEigenSolver` and `TPZKrylovEigenSolver`
compute eigen*values* with LAPACK (`PZ_USING_LAPACK`) and do not use the
Eigen3 library at all.

## The rule: packages are a BUILD option of NeoPZ

| package | NeoPZ cmake option | macro seen by user code | enables |
|---|---|---|---|
| METIS | `-DUSING_METIS=ON` | `PZ_USING_METIS` | `RenumType::EMetis` |
| LAPACK/OpenBLAS | `-DUSING_LAPACK=ON` | `PZ_USING_LAPACK` | `TPZLapackEigenSolver`, BLAS products in `TPZFMatrix` |
| MKL | `-DUSING_MKL=ON` | `PZ_USING_MKL` | `TPZSSpStructMatrix`/`TPZSpStructMatrix` (Pardiso), LAPACK via MKL |
| Eigen | `-DUSING_EIGEN=ON` | `PZ_USING_EIGEN` | symmetric `TPZSSpStructMatrix` backed by `TPZEigenSparseMatrix` (Eigen sparse Cholesky/LDLt) when MKL is off; the non-symmetric `TPZSpStructMatrix` still needs MKL |
| MUMPS | `-DUSING_MUMPS=ON` | `PZ_USING_MUMPS` | `TPZSSpStructMatrixMumps`/`TPZSpStructMatrixMumps` |

The macros come with `NeoPZ::pz` (INTERFACE_COMPILE_DEFINITIONS), so user
code just guards with `#ifdef PZ_USING_...` — **including the `#include`**
of headers that only exist with the package.

## Step by step

1. **Renumbering** — `TPZLinearAnalysis an(cmesh, RenumType::EMetis)` under
   `#ifdef PZ_USING_METIS`, default constructor otherwise.
2. **Sparse direct solver** — `#if defined(PZ_USING_MKL) || defined(PZ_USING_EIGEN)`
   → `TPZSSpStructMatrix` (its matrix is Pardiso with MKL,
   `TPZEigenSparseMatrix` with Eigen), `#elif defined(PZ_USING_MUMPS)` →
   `TPZSSpStructMatrixMumps`, `#else` → `TPZSkylineStructMatrix`; all with
   `TPZStepSolver` + `ELDLt`. Without MKL and Eigen, `TPZSSpStructMatrix`
   compiles but stops (`DebugStop`) when it creates the matrix.
3. **Dense matrices for LAPACK** — assemble with `TPZFStructMatrix<STATE>`
   and `RenumType::ENone` (same equation numbering for K and M), then take
   `an.MatrixSolver<STATE>().Matrix()`.
4. **Mass matrix** — the same mesh with a `TPZL2Projection<STATE>` material.
5. **Generalised eigenproblem** — `TPZLapackEigenSolver<STATE> eig;
   eig.SetAsGeneralised(true); eig.SetMatrixA(new TPZFMatrix<STATE>(K));
   eig.SetMatrixB(new TPZFMatrix<STATE>(M)); eig.Solve(lambda);` with
   `TPZVec<CSTATE> lambda` (eigenvalues are complex). The
   `SolveGeneralisedEigenProblem(A, B, w)` overloads are **protected**.
6. **Check** — Dirichlet by penalty sends boundary modes to ~1e12; the
   smallest physical eigenvalue of the unit square is `2π² ≈ 19.739`.

For large problems use `TPZEigenAnalysis` + `TPZKrylovEigenSolver`
(Arnoldi; needs LAPACK too). A generalised problem in `TPZEigenAnalysis`
requires materials implementing `TPZMatGeneralisedEigenVal` (e.g. the
electromagnetic `TPZWgma` family) — `TPZMatPoisson` does not.

## Complete code (compilable)

```cpp
// metis_lapack_eigen.cpp — Reference solution: NeoPZ with its optional
// external packages (METIS, LAPACK, MKL/Pardiso, Eigen, MUMPS), written so that the
// SAME source compiles and runs on any installation.
//
//   1) -∇²u = 1 on the unit square, u = 0 on the boundary, solved with
//      METIS renumbering + the best sparse direct solver available;
//   2) the first eigenvalues of the Dirichlet Laplacian, K x = λ M x,
//      with TPZLapackEigenSolver (exact: λ_11 = 2π² ≈ 19.739).
//
// The optional packages are switched on when NeoPZ is BUILT
// (cmake -DUSING_METIS=ON -DUSING_LAPACK=ON -DUSING_MKL=ON / -DUSING_EIGEN=ON /
//  -DUSING_MUMPS=ON)
// and announced to user code by the PZ_USING_* macros that NeoPZ::pz exports.

#include "pzgmesh.h"                     // TPZGeoMesh
#include "TPZGeoMeshTools.h"             // TPZGeoMeshTools::CreateGeoMeshOnGrid
#include "MMeshType.h"                   // MMeshType::EQuadrilateral
#include "pzcmesh.h"                     // TPZCompMesh
#include "Poisson/TPZMatPoisson.h"       // TPZMatPoisson<STATE>  (stiffness K)
#include "Projection/TPZL2Projection.h"  // TPZL2Projection<STATE> (mass M)
#include "TPZLinearAnalysis.h"           // TPZLinearAnalysis, RenumType
#include "pzskylstrmatrix.h"             // TPZSkylineStructMatrix (always available)
#include "pzfstrmatrix.h"                // TPZFStructMatrix (dense, for LAPACK)
#include "pzstepsolver.h"                // TPZStepSolver
#include "pzmanvector.h"                 // TPZManVector
#include "pzfmatrix.h"                   // TPZFMatrix
#if defined(PZ_USING_MKL) || defined(PZ_USING_EIGEN)
#include "TPZSSpStructMatrix.h"          // symmetric sparse: Pardiso (MKL) or Eigen
#elif defined(PZ_USING_MUMPS)
#include "TPZSSpStructMatrixMumps.h"     // symmetric sparse + MUMPS
#endif
#ifdef PZ_USING_LAPACK
#include "TPZLapackEigenSolver.h"        // TPZLapackEigenSolver<STATE>
#endif
#include <algorithm>
#include <cmath>
#include <iostream>
#include <vector>

enum EMatid { ENone, EDomain, EBC };

TPZGeoMesh *CreateGMesh(int nDiv);
TPZCompMesh *CreateCMesh(TPZGeoMesh *gmesh, int pOrder, bool mass);
void SolvePoisson(TPZCompMesh *cmesh);
void Eigenvalues(TPZGeoMesh *gmesh, int pOrder);

int main() {
    constexpr int pOrder{2};
    TPZGeoMesh *gmesh = CreateGMesh(6);

    TPZCompMesh *cmesh = CreateCMesh(gmesh, pOrder, false);
    SolvePoisson(cmesh);
    delete cmesh;

    Eigenvalues(gmesh, pOrder);
    delete gmesh;
    return 0;
}

TPZGeoMesh *CreateGMesh(int nDiv) {
    const TPZManVector<REAL, 3> minX = {0., 0., 0.};
    const TPZManVector<REAL, 3> maxX = {1., 1., 0.};
    const TPZManVector<int, 2> nDivs = {nDiv, nDiv};
    const TPZManVector<int, 5> matIds = {EDomain, EBC, EBC, EBC, EBC};
    return TPZGeoMeshTools::CreateGeoMeshOnGrid(2, minX, maxX, matIds, nDivs,
                                                MMeshType::EQuadrilateral, true);
}

// mass == false → Poisson (stiffness, Dirichlet by penalty)
// mass == true  → L2 projection material (its matrix is the mass matrix M)
TPZCompMesh *CreateCMesh(TPZGeoMesh *gmesh, int pOrder, bool mass) {
    constexpr int dim{2};
    auto *cmesh = new TPZCompMesh(gmesh);
    cmesh->SetDimModel(dim);
    cmesh->SetDefaultOrder(pOrder);
    cmesh->SetAllCreateFunctionsContinuous();
    if (mass) {
        cmesh->InsertMaterialObject(new TPZL2Projection<STATE>(EDomain, dim));
        cmesh->SetAllCreateFunctionsContinuous();
        // AutoBuild only creates elements of inserted material ids:
        // the boundary elements (EBC) are skipped here — same connects.
    } else {
        auto *mat = new TPZMatPoisson<STATE>(EDomain, dim);
        mat->SetForcingFunction(
            [](const TPZVec<REAL> &, TPZVec<STATE> &f) { f[0] = 1.; }, pOrder);
        cmesh->InsertMaterialObject(mat);
        TPZFMatrix<STATE> val1(1, 1, 0.);
        TPZManVector<STATE, 1> val2 = {0.};
        cmesh->InsertMaterialObject(mat->CreateBC(mat, EBC, 0, val1, val2));
    }
    cmesh->AutoBuild();
    return cmesh;
}

// ── 1) METIS renumbering + portable choice of sparse solver ──────────────
void SolvePoisson(TPZCompMesh *cmesh) {
#ifdef PZ_USING_METIS
    TPZLinearAnalysis an(cmesh, RenumType::EMetis);   // fill-reducing ordering
    std::cout << "renumbering: METIS\n";
#else
    TPZLinearAnalysis an(cmesh);                      // default (Sloan/Cuthill-McKee)
    std::cout << "renumbering: default (NeoPZ built without METIS)\n";
#endif

#if defined(PZ_USING_MKL) || defined(PZ_USING_EIGEN)
    // the sparse matrix behind it is TPZSYsmpMatrixPardiso with MKL and
    // TPZEigenSparseMatrix (Eigen's SimplicialLDLT) with USING_EIGEN
    TPZSSpStructMatrix<STATE> strmat(cmesh);
#ifdef PZ_USING_MKL
    std::cout << "solver: Pardiso (MKL)\n";
#else
    std::cout << "solver: Eigen sparse LDLt (TPZEigenSparseMatrix)\n";
#endif
#elif defined(PZ_USING_MUMPS)
    TPZSSpStructMatrixMumps<STATE> strmat(cmesh);     // MUMPS
    std::cout << "solver: MUMPS\n";
#else
    TPZSkylineStructMatrix<STATE> strmat(cmesh);      // NeoPZ's own skyline
    std::cout << "solver: skyline (no MKL/Eigen/MUMPS)\n";
#endif
    strmat.SetNumThreads(4);
    an.SetStructuralMatrix(strmat);
    TPZStepSolver<STATE> solver;
    solver.SetDirect(ELDLt);
    an.SetSolver(solver);
    an.Assemble();
    an.Solve();
    std::cout << "Poisson solved, NEquations = " << cmesh->NEquations() << '\n';
}

#ifdef PZ_USING_LAPACK
// Assemble the DENSE matrix of a mesh. RenumType::ENone keeps the equation
// numbering of the connects, so K and M (two meshes built the same way on
// the same TPZGeoMesh) share the numbering.
TPZFMatrix<STATE> AssembleDense(TPZCompMesh *cmesh) {
    TPZLinearAnalysis an(cmesh, RenumType::ENone);
    TPZFStructMatrix<STATE> strmat(cmesh);
    an.SetStructuralMatrix(strmat);
    TPZStepSolver<STATE> solver;
    solver.SetDirect(ELU);   // only to hold the matrix: we never call Solve()
    an.SetSolver(solver);
    an.Assemble();
    auto *full = dynamic_cast<TPZFMatrix<STATE> *>(
        an.MatrixSolver<STATE>().Matrix().operator->());
    return *full;
}
#endif

// ── 2) Generalised eigenproblem K x = λ M x with LAPACK ──────────────────
void Eigenvalues(TPZGeoMesh *gmesh, int pOrder) {
#ifdef PZ_USING_LAPACK
    TPZCompMesh *kmesh = CreateCMesh(gmesh, pOrder, false);
    TPZCompMesh *mmesh = CreateCMesh(gmesh, pOrder, true);
    TPZFMatrix<STATE> K = AssembleDense(kmesh);
    TPZFMatrix<STATE> M = AssembleDense(mmesh);

    // Public API: hand the matrices over as TPZAutoPointer, flag the problem
    // as generalised and call Solve (the (A, B, w) overloads are protected)
    TPZLapackEigenSolver<STATE> eig;
    eig.SetAsGeneralised(true);
    eig.SetMatrixA(new TPZFMatrix<STATE>(K));
    eig.SetMatrixB(new TPZFMatrix<STATE>(M));
    TPZVec<CSTATE> lambda;   // eigenvalues are ALWAYS complex (CSTATE)
    eig.Solve(lambda);

    // Dirichlet by penalty pushes the boundary modes to ~1e12: keep the
    // physical (small) ones and sort them
    std::vector<double> lam;
    for (int i = 0; i < lambda.size(); i++) {
        if (std::abs(lambda[i].real()) < 1.e6) lam.push_back(lambda[i].real());
    }
    std::sort(lam.begin(), lam.end());
    const double exact = 2. * M_PI * M_PI;
    std::cout << "first eigenvalues:";
    for (size_t i = 0; i < std::min<size_t>(4, lam.size()); i++) std::cout << ' ' << lam[i];
    std::cout << "\nlambda_1 = " << lam[0] << "  (exact 2*pi^2 = " << exact
              << ", rel. error " << std::abs(lam[0] - exact) / exact << ")\n";
    delete kmesh;
    delete mmesh;
#else
    std::cout << "eigenvalues skipped: NeoPZ built without LAPACK (USING_LAPACK=ON)\n";
#endif
}
```

## Common mistakes

- **`TPZSSpStructMatrix` guarded only by `PZ_USING_MKL`** — portable, but an
  Eigen build then falls back to skyline; test `PZ_USING_EIGEN` too.
- **`TPZSpStructMatrix` (non-symmetric) with Eigen** — `TPZEigenSparseMatrix`
  is symmetric (derives from `TPZSYsmpMatrix`); only `TPZSSpStructMatrix`
  uses it. A non-symmetric sparse matrix without MKL means
  `TPZSpStructMatrixMumps` or `TPZFStructMatrix`/skyline.
- **`RenumType::EMetis` without `PZ_USING_METIS`** — compiles, then NeoPZ
  stops at runtime because METIS is not linked.
- **`#include "TPZSSpStructMatrixMumps.h"` outside the guard** — the header
  is not installed when NeoPZ was built without MUMPS.
- **`TPZVec<STATE>` for eigenvalues** — the solver API uses `CSTATE`.
- **Calling `SolveGeneralisedEigenProblem(K, M, w)`** — protected; use
  `SetMatrixA/SetMatrixB` + `Solve`.
- **Assembling K and M with different renumbering** — the matrices then
  describe different orderings; use `RenumType::ENone` for both.
