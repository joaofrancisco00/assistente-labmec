// convergence_analytic.cpp — Reference solution: h-convergence study with
// NeoPZ's ready-made analytic solutions (TPZAnalyticSolution /
// TLaplaceExample1), the verification step of every LabMeC paper code
//
//   −Δu = f in [0,1]²,   u = u_exact on the boundary,
//   u_exact = cos(πx)cos(πy)  (TLaplaceExample1::ECosCos, nonzero on ∂Ω)
//
// For p = 1, 2 and h = 1/2 … 1/32 it prints the L2 / H1-semi errors and the
// observed rates log2(e_h / e_{h/2}); expected L2 ≈ p+1, H1 ≈ p.

#include "pzgmesh.h"                     // TPZGeoMesh
#include "TPZGeoMeshTools.h"             // TPZGeoMeshTools::CreateGeoMeshOnGrid
#include "MMeshType.h"                   // MMeshType::EQuadrilateral
#include "pzcmesh.h"                     // TPZCompMesh
#include "Poisson/TPZMatPoisson.h"       // TPZMatPoisson
#include "TPZBndCondT.h"                 // TPZBndCondT
#include "TPZAnalyticSolution.h"         // TLaplaceExample1
#include "TPZLinearAnalysis.h"           // TPZLinearAnalysis
#include "pzskylstrmatrix.h"             // TPZSkylineStructMatrix
#include "pzstepsolver.h"                // TPZStepSolver
#include "pzmanvector.h"                 // TPZManVector
#include "TPZSimpleTimer.h"              // TPZSimpleTimer
#include <cmath>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <vector>

enum EMatid { ENone, EDomain, EBC };

struct Result { int nDiv; int64_t neq; REAL l2; REAL h1semi; double ms; };

Result SolveLevel(TLaplaceExample1 &exact, int pOrder, int nDiv) {
    TPZSimpleTimer timer("level");   // wall time, read with ReturnTimeDouble() (ms)
    const TPZManVector<REAL, 3> minX = {0., 0., 0.};
    const TPZManVector<REAL, 3> maxX = {1., 1., 0.};
    const TPZManVector<int, 2> nDivs = {nDiv, nDiv};
    const TPZManVector<int, 5> matIds = {EDomain, EBC, EBC, EBC, EBC};
    TPZGeoMesh *gmesh = TPZGeoMeshTools::CreateGeoMeshOnGrid(
        2, minX, maxX, matIds, nDivs, MMeshType::EQuadrilateral, true);

    TPZCompMesh *cmesh = new TPZCompMesh(gmesh);
    cmesh->SetDefaultOrder(pOrder);
    cmesh->SetDimModel(2);
    cmesh->SetAllCreateFunctionsContinuous();

    auto *mat = new TPZMatPoisson<STATE>(EDomain, 2);
    // forcing term and exact solution come from the analytic object; the
    // polynomial order tells NeoPZ how much to over-integrate them
    mat->SetForcingFunction(exact.ForceFunc(), exact.ForcingFunction()->PolynomialOrder());
    mat->SetExactSol(exact.ExactSolution(), 5);
    cmesh->InsertMaterialObject(mat);

    // Dirichlet with the exact solution as boundary data (val2 is ignored
    // when a forcing function is set on the BC)
    TPZFMatrix<STATE> val1(1, 1, 0.);
    TPZManVector<STATE, 1> val2 = {0.};
    auto *bc = mat->CreateBC(mat, EBC, 0, val1, val2);
    bc->SetForcingFunctionBC(exact.ExactSolution(), 5);
    cmesh->InsertMaterialObject(bc);
    cmesh->AutoBuild();

    TPZLinearAnalysis an(cmesh);
    TPZSkylineStructMatrix<STATE> strmat(cmesh);
    an.SetStructuralMatrix(strmat);
    TPZStepSolver<STATE> solver;
    solver.SetDirect(ECholesky);
    an.SetSolver(solver);
    an.Assemble();
    an.Solve();

    // TPZMatPoisson errors: [0] H1, [1] L2, [2] H1 semi-norm
    an.SetExact(exact.ExactSolution(), 5);
    TPZManVector<REAL, 3> err(3, 0.);                 // PRE-SIZED
    std::stringstream log;                            // keep the report out of stdout
    an.PostProcessError(err, false, log);

    Result r{nDiv, cmesh->NEquations(), err[1], err[2], timer.ReturnTimeDouble()};
    delete cmesh;
    delete gmesh;
    return r;
}

int main() {
    TLaplaceExample1 exact;
    exact.fExact = TLaplaceExample1::ECosCos;
    exact.fDimension = 2;
    // ForcingFunction() returns −div(K∇u) times fSignConvention; TPZMatPoisson
    // solves −Δu = f, so the default (+1) is right. Flip it to −1 for a
    // material written as Δu = f.
    exact.fSignConvention = 1;

    bool ok = true;
    for (int p = 1; p <= 2; p++) {
        std::vector<Result> res;
        for (int nDiv = 2; nDiv <= 32; nDiv *= 2) res.push_back(SolveLevel(exact, p, nDiv));
        std::cout << "p = " << p << "  (" << exact.Name() << ")\n"
                  << "   h      neq      L2 error   rate   H1semi err  rate   time(ms)\n";
        REAL lastL2 = 0., lastH1 = 0.;
        for (size_t i = 0; i < res.size(); i++) {
            std::cout << std::setw(5) << "1/" + std::to_string(res[i].nDiv) << std::setw(8) << res[i].neq
                      << std::scientific << std::setprecision(3) << std::setw(13) << res[i].l2;
            if (i > 0) {
                lastL2 = std::log2(res[i - 1].l2 / res[i].l2);
                lastH1 = std::log2(res[i - 1].h1semi / res[i].h1semi);
                std::cout << std::fixed << std::setprecision(2) << std::setw(7) << lastL2;
            } else {
                std::cout << "      -";
            }
            std::cout << std::scientific << std::setprecision(3) << std::setw(13) << res[i].h1semi;
            if (i > 0) std::cout << std::fixed << std::setprecision(2) << std::setw(7) << lastH1;
            else std::cout << "      -";
            std::cout << std::fixed << std::setprecision(1) << std::setw(10) << res[i].ms << '\n';
        }
        std::cout << std::defaultfloat;
        if (std::abs(lastL2 - (p + 1)) > 0.2 || std::abs(lastH1 - p) > 0.2) ok = false;
    }
    std::cout << (ok ? "rates OK" : "unexpected rates") << '\n';
    return ok ? 0 : 1;
}
