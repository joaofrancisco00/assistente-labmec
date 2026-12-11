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
