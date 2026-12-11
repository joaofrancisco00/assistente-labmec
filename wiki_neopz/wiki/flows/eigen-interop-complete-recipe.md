# Complete recipe: exchange matrices between NeoPZ (TPZFMatrix) and Eigen3

How to move data between `TPZFMatrix<STATE>` and Eigen
(`#include <Eigen/Dense>`, header-only). Use this when the user asks to use
Eigen with NeoPZ, convert a `TPZFMatrix`, post-process the stiffness matrix
or the solution with Eigen, or check a NeoPZ solve.

**Eigen3 ≠ eigenvalues.** Inside NeoPZ the only class that uses the Eigen3
library is `TPZEigenSparseMatrix` (with `-DUSING_EIGEN=ON`, behind
`TPZSSpStructMatrix` when MKL is off). `TPZEigenAnalysis`,
`TPZLapackEigenSolver` and `TPZKrylovEigenSolver` solve eigen*value*
problems with LAPACK and are unrelated to Eigen3.

## Step by step

1. **Layout** — `TPZFMatrix` stores its entries contiguously in
   **column-major** order, the same as Eigen's default. So
   `Eigen::Map<Eigen::MatrixXd>(&A(0,0), A.Rows(), A.Cols())` is a
   zero-copy view (never `RowMajor`).
2. **Assembled system** — `TPZFStructMatrix<STATE>` gives a dense
   `TPZFMatrix`; take it from `an.MatrixSolver<STATE>().Matrix()` and the
   load vector from `an.Rhs()` (a `TPZSolutionMatrix`, convertible to
   `TPZFMatrix<STATE>&`).
3. **Copy before `Solve()`** — NeoPZ's direct solvers factorize the matrix
   **in place**; copy into an `Eigen::MatrixXd` first.
4. **Back to NeoPZ** — create `TPZFMatrix<STATE> A(rows, cols)` and assign
   through a `Map` over `&A(0,0)`.
5. **Sparse** — for big meshes do not build a dense matrix; use the sparse
   struct matrices and Eigen's `SparseMatrix` from triplets instead.

## How to build

```cmake
find_package(Eigen3 REQUIRED NO_MODULE)
target_link_libraries(app PRIVATE NeoPZ::pz Eigen3::Eigen)
```

Packages: MSYS2 `mingw-w64-ucrt-x86_64-eigen3` (Eigen 5: do not ask for
version 3.3 in `find_package`), Ubuntu `libeigen3-dev`, Homebrew `eigen`.
Without CMake: `-I/usr/include/eigen3` (MSYS2: `-I/ucrt64/include/eigen3`).

## Complete code (compilable)

```cpp
// eigen_interop.cpp — Reference solution: exchange matrices between NeoPZ
// (TPZFMatrix) and Eigen3 (Eigen::MatrixXd / VectorXd)
//
// Solves 2D Poisson with NeoPZ, copies the assembled stiffness matrix and
// load vector into Eigen, solves the same system with Eigen::LDLT and
// compares with NeoPZ's solution.
//
// Key facts:
//  - TPZFMatrix<STATE> stores its entries contiguously in COLUMN-MAJOR order
//    (like Eigen's default), so Eigen::Map over &A(0,0) views it without copy.
//  - Eigen is header-only: find_package(Eigen3) + Eigen3::Eigen, or -I.../eigen3.

#include <Eigen/Dense>                 // Eigen::MatrixXd, Eigen::Map, LDLT
#include "pzgmesh.h"                   // TPZGeoMesh
#include "TPZGeoMeshTools.h"           // TPZGeoMeshTools::CreateGeoMeshOnGrid
#include "MMeshType.h"                 // MMeshType::ETriangular
#include "pzcmesh.h"                   // TPZCompMesh
#include "Poisson/TPZMatPoisson.h"     // TPZMatPoisson<STATE>
#include "TPZLinearAnalysis.h"         // TPZLinearAnalysis
#include "pzfstrmatrix.h"              // TPZFStructMatrix (dense matrix)
#include "pzstepsolver.h"              // TPZStepSolver
#include "pzmanvector.h"               // TPZManVector
#include "pzfmatrix.h"                 // TPZFMatrix
#include <iostream>

enum EMatid { ENone, EDomain, EBC };

// TPZFMatrix → Eigen (zero-copy view; valid while the TPZFMatrix lives)
Eigen::Map<Eigen::MatrixXd> AsEigen(TPZFMatrix<STATE> &A) {
    return Eigen::Map<Eigen::MatrixXd>(&A(0, 0), A.Rows(), A.Cols());
}

// Eigen → TPZFMatrix (copy; Eigen::MatrixXd is column-major too)
TPZFMatrix<STATE> ToTPZ(const Eigen::MatrixXd &E) {
    TPZFMatrix<STATE> A(E.rows(), E.cols());
    Eigen::Map<Eigen::MatrixXd>(&A(0, 0), E.rows(), E.cols()) = E;
    return A;
}

TPZCompMesh *CreateCMesh(TPZGeoMesh *gmesh, int pOrder) {
    constexpr int dim{2};
    auto *cmesh = new TPZCompMesh(gmesh);
    cmesh->SetDimModel(dim);
    cmesh->SetDefaultOrder(pOrder);
    cmesh->SetAllCreateFunctionsContinuous();
    auto *mat = new TPZMatPoisson<STATE>(EDomain, dim);
    mat->SetForcingFunction(
        [](const TPZVec<REAL> &x, TPZVec<STATE> &f) { f[0] = 1. + x[0]; }, pOrder);
    cmesh->InsertMaterialObject(mat);
    TPZFMatrix<STATE> val1(1, 1, 0.);
    TPZManVector<STATE, 1> val2 = {0.};
    cmesh->InsertMaterialObject(mat->CreateBC(mat, EBC, 0, val1, val2));
    cmesh->AutoBuild();
    return cmesh;
}

int main() {
    const TPZManVector<REAL, 3> minX = {0., 0., 0.};
    const TPZManVector<REAL, 3> maxX = {1., 1., 0.};
    const TPZManVector<int, 2> nDivs = {4, 4};
    const TPZManVector<int, 5> matIds = {EDomain, EBC, EBC, EBC, EBC};
    TPZGeoMesh *gmesh = TPZGeoMeshTools::CreateGeoMeshOnGrid(
        2, minX, maxX, matIds, nDivs, MMeshType::ETriangular, true);
    TPZCompMesh *cmesh = CreateCMesh(gmesh, 2);

    TPZLinearAnalysis an(cmesh);
    TPZFStructMatrix<STATE> strmat(cmesh);   // dense: easy to hand to Eigen
    an.SetStructuralMatrix(strmat);
    TPZStepSolver<STATE> solver;
    solver.SetDirect(ELU);
    an.SetSolver(solver);
    an.Assemble();

    // Copy K and F BEFORE Solve(): the direct solver factorizes K in place
    auto *K = dynamic_cast<TPZFMatrix<STATE> *>(an.MatrixSolver<STATE>().Matrix().operator->());
    const Eigen::MatrixXd Ke = AsEigen(*K);
    TPZFMatrix<STATE> &rhs = an.Rhs();       // TPZSolutionMatrix → TPZFMatrix<STATE>&
    const Eigen::VectorXd Fe = AsEigen(rhs).col(0);

    an.Solve();
    TPZFMatrix<STATE> &sol = an.Solution();
    const Eigen::VectorXd uPZ = AsEigen(sol).col(0);

    const Eigen::VectorXd uEigen = Ke.ldlt().solve(Fe);
    const double diff = (uEigen - uPZ).norm() / uPZ.norm();
    std::cout << "NEquations: " << Ke.rows() << '\n'
              << "||K||_F (Eigen): " << Ke.norm() << '\n'
              << "relative difference NeoPZ x Eigen: " << diff << '\n';

    // and back: an Eigen product as a TPZFMatrix
    const TPZFMatrix<STATE> KK = ToTPZ(Ke.transpose() * Ke);
    std::cout << "KtK is " << KK.Rows() << "x" << KK.Cols() << '\n';

    delete cmesh;
    delete gmesh;
    return diff < 1.e-8 ? 0 : 1;
}
```

## Python post-processing of the NeoPZ VTK (PyVista)

```python
import pyvista as pv             # pip install pyvista
mesh = pv.read("poisson2d.0.vtk")       # TPZVTKGenerator writes <name>.<step>.vtk
print(mesh.point_data.keys())           # e.g. ['Solution', 'Derivative']
u = mesh.point_data["Solution"]
print("max u =", u.max())
mesh.plot(scalars="Solution", show_edges=True)   # or mesh.save("out.vtu")
```

## Common mistakes

- **`Eigen::Map<..., Eigen::RowMajor>` over a `TPZFMatrix`** — transposes
  the data silently.
- **Reading the matrix after `an.Solve()`** — it holds the factorization.
- **`#include <eigen3/Eigen/Dense>`** — works only by accident on some
  systems; include `<Eigen/Dense>` and add the `eigen3` folder (or use
  `Eigen3::Eigen`).
- **Confusing Eigen3 with NeoPZ's own eigen*value* classes**
  (`TPZEigenAnalysis`, `TPZLapackEigenSolver`) — unrelated.
