// pardiso_sparse.cpp — Reference solution: using Pardiso (MKL) or MUMPS as the
// sparse direct solver of a TPZLinearAnalysis, with a portable fallback.
//
//   -∇²u = 1 in [0,1]×[0,1],  u = 0 on the boundary
//
// Pardiso is not a decomposition type: there is no SetDirect(EPardiso).
// It is the matrix that the sparse structural matrix creates when NeoPZ was
// built with USING_MKL=ON:
//   TPZSSpStructMatrix -> TPZSYsmpMatrixPardiso  (symmetric:     ELDLt / ECholesky)
//   TPZSpStructMatrix  -> TPZFYsmpMatrixPardiso  (non-symmetric: ELU)
// With the skyline structural matrix, SetDirect keeps using NeoPZ's own
// skyline factorization even when MKL is available.
// Checked against the snapshot in base_de_dados/neopz
// (StrMatrix/TPZSSpStructMatrix.cpp, StrMatrix/TPZSpStructMatrix.cpp).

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

// The solver is chosen by the STRUCTURAL MATRIX; the decomposition only says
// which factorization that matrix runs (ELDLt for this symmetric problem).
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
