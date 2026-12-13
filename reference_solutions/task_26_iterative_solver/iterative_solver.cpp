// iterative_solver.cpp — Reference solution: iterative solvers (CG, GMRES)
// with the preconditioners of TPZAnalysis::BuildPreconditioner.
//
//   -Laplace(u) = 1 in [0,1]x[0,1], u = 0 on the boundary, p = 2 triangles.
//
// The current API is
//   TPZMatrixSolver<STATE> *precond =
//       an.BuildPreconditioner<STATE>(Precond::BlockJacobi, overlap);
// (namespace Precond, enum Type { Jacobi, BlockJacobi, Element, NodeCentered },
// in Analysis/TPZAnalysis.h). The old enum TPZAnalysis::EBlockJacobi no longer
// exists. BuildPreconditioner reads the solver's matrix, so it is called AFTER
// Assemble(); the iterative TPZStepSolver shares that same matrix.
// Checked against Analysis/TPZAnalysis.h/.cpp and Solvers/pzstepsolver.h.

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
