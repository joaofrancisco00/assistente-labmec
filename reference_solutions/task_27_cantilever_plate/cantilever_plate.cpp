// cantilever_plate.cpp — Reference solution: 2D linear elasticity with a
// different boundary condition on each side, checked against analytic values.
//
//   1. Cantilever beam [0,L]x[0,H], plane stress, clamped on the left side.
//      a) tip load P on the right side   -> tip deflection P L^3 / (3 E I)
//      b) self-weight (body force fy)    -> tip deflection w L^4 / (8 E I)
//   2. Plate [0,2]x[0,1] in uniaxial tension: symmetry (roller) supports on
//      the left and bottom sides, traction on the right side. The exact
//      solution is sigma_x = t, ux = t x / E, uy = -nu t y / E.
//
// Also shows the small mesh queries that are often guessed wrong:
// element area (TPZGeoEl::Volume), the integral of a field
// (TPZCompMesh::Integrate) and the value at a point
// (TPZGeoMesh::FindElement + TPZCompEl::Solution).

#include "pzgmesh.h"                     // TPZGeoMesh, FindElement
#include "pzgeoel.h"                     // TPZGeoEl::Volume
#include "TPZGeoMeshTools.h"             // TPZGeoMeshTools::CreateGeoMeshOnGrid
#include "MMeshType.h"                   // MMeshType::EQuadrilateral
#include "pzcmesh.h"                     // TPZCompMesh, Integrate
#include "pzcompel.h"                    // TPZCompEl::Solution
#include "Elasticity/TPZElasticity2D.h"  // TPZElasticity2D
#include "TPZLinearAnalysis.h"           // TPZLinearAnalysis
#include "pzskylstrmatrix.h"             // TPZSkylineStructMatrix
#include "pzstepsolver.h"                // TPZStepSolver
#include "pzmanvector.h"                 // TPZManVector
#include "pzfmatrix.h"                   // TPZFMatrix
#include "pzvec.h"                       // TPZVec
#include <cmath>
#include <iostream>
#include <set>
#include <sstream>

// CreateGeoMeshOnGrid creates the 2D boundary ids in the order
// bottom, right, top, left
enum EMatid { ENone, EDomain, EBottom, ERight, ETop, ELeft };

// ── Problem data (named once, used everywhere) ───────────────────────────
constexpr REAL youngModulus{1000.};
constexpr REAL poissonRatio{0.3};
constexpr int planeStress{1};            // 1 = plane stress, 0 = plane strain
constexpr int nThreads{4};

constexpr REAL beamLength{10.}, beamHeight{1.};
constexpr int beamDivX{40}, beamDivY{4};
constexpr REAL tipLoad{1.};              // total vertical load on the tip (downwards)
constexpr REAL selfWeight{0.01};         // body force per unit area (downwards)

constexpr REAL plateLength{2.}, plateHeight{1.};
constexpr REAL plateTraction{10.};       // traction t on the right side

TPZGeoMesh *CreateGMesh(REAL lx, REAL ly, int nx, int ny) {
    const TPZManVector<REAL, 3> minX = {0., 0., 0.};
    const TPZManVector<REAL, 3> maxX = {lx, ly, 0.};
    const TPZManVector<int, 2> nDivs = {nx, ny};
    const TPZManVector<int, 5> matIds = {EDomain, EBottom, ERight, ETop, ELeft};
    return TPZGeoMeshTools::CreateGeoMeshOnGrid(2, minX, maxX, matIds, nDivs,
                                                MMeshType::EQuadrilateral, true);
}

// bcType/bcVal[side] for the sides bottom, right, top, left (index = id - EBottom)
TPZCompMesh *CreateCMesh(TPZGeoMesh *gmesh, int pOrder, REAL fy,
                         const int bcType[4], const REAL bcVal[4][2]) {
    auto *cmesh = new TPZCompMesh(gmesh);
    cmesh->SetDimModel(2);
    cmesh->SetDefaultOrder(pOrder);
    cmesh->SetAllCreateFunctionsContinuous();

    // E, nu and the body force go in the constructor: it is the only call that
    // initializes the constitutive law (TPZElasticity2D has no SetYoungModulus,
    // SetPoissonRatio or SetThickness; the thickness is 1)
    auto *mat = new TPZElasticity2D(EDomain, youngModulus, poissonRatio, 0., fy, planeStress);
    cmesh->InsertMaterialObject(mat);

    // 2 state variables (ux, uy): val1 is 2x2 and val2 has 2 entries
    //   type 0: Dirichlet, val2 = (ux, uy)
    //   type 1: Neumann,   val2 = traction (tx, ty) per unit length
    //   type 3: roller,    val2 = direction whose displacement is set to zero
    for (int side = 0; side < 4; side++) {
        TPZFMatrix<STATE> val1(2, 2, 0.);
        TPZManVector<STATE, 2> val2 = {bcVal[side][0], bcVal[side][1]};
        cmesh->InsertMaterialObject(mat->CreateBC(mat, EBottom + side, bcType[side], val1, val2));
    }
    cmesh->AutoBuild();
    return cmesh;
}

void Solve(TPZCompMesh *cmesh) {
    TPZLinearAnalysis an(cmesh);
    TPZSkylineStructMatrix<STATE> strmat(cmesh);
    strmat.SetNumThreads(nThreads);      // threads are set on the structural matrix
    an.SetStructuralMatrix(strmat);
    TPZStepSolver<STATE> solver;
    solver.SetDirect(ECholesky);         // symmetric positive definite stiffness
    an.SetSolver(solver);
    an.Assemble();
    an.Solve();                          // also loads the solution into cmesh
}

// Value of a post-processing variable at a physical point
TPZManVector<STATE, 3> ValueAt(TPZCompMesh *cmesh, REAL x, REAL y, const std::string &var) {
    TPZGeoMesh *gmesh = cmesh->Reference();
    TPZManVector<REAL, 3> xp = {x, y, 0.};
    TPZManVector<REAL, 3> qsi(2, 0.);
    int64_t startEl = 0;
    TPZGeoEl *gel = gmesh->FindElement(xp, qsi, startEl, 2);
    TPZManVector<STATE, 3> sol(3, 0.);
    if (!gel || !gel->Reference()) return sol;
    TPZCompEl *cel = gel->Reference();
    const int varIndex = cel->Material()->VariableIndex(var);
    cel->Solution(qsi, varIndex, sol);
    return sol;
}

int main() {
    std::ostringstream report;
    const REAL inertia = beamHeight * beamHeight * beamHeight / 12.;   // unit thickness

    // ── 1a. Cantilever with a tip load ────────────────────────────────────
    {
        TPZGeoMesh *gmesh = CreateGMesh(beamLength, beamHeight, beamDivX, beamDivY);
        const int type[4] = {1, 1, 1, 0};                  // free, load, free, clamped
        const REAL val[4][2] = {{0., 0.}, {0., -tipLoad / beamHeight}, {0., 0.}, {0., 0.}};
        TPZCompMesh *cmesh = CreateCMesh(gmesh, 2, 0., type, val);
        Solve(cmesh);
        const REAL uy = ValueAt(cmesh, beamLength, beamHeight / 2., "Displacement")[1];
        const REAL beam = tipLoad * std::pow(beamLength, 3) / (3. * youngModulus * inertia);
        report << "cantilever, tip load:    tip uy = " << uy
               << "   Euler-Bernoulli = " << -beam << '\n';
        delete cmesh;
        delete gmesh;
    }
    // ── 1b. Cantilever under self-weight ──────────────────────────────────
    {
        TPZGeoMesh *gmesh = CreateGMesh(beamLength, beamHeight, beamDivX, beamDivY);
        const int type[4] = {1, 1, 1, 0};
        const REAL val[4][2] = {{0., 0.}, {0., 0.}, {0., 0.}, {0., 0.}};
        TPZCompMesh *cmesh = CreateCMesh(gmesh, 2, -selfWeight, type, val);
        Solve(cmesh);
        const REAL uy = ValueAt(cmesh, beamLength, beamHeight / 2., "Displacement")[1];
        const REAL w = selfWeight * beamHeight;            // load per unit length
        const REAL beam = w * std::pow(beamLength, 4) / (8. * youngModulus * inertia);
        report << "cantilever, self-weight: tip uy = " << uy
               << "   Euler-Bernoulli = " << -beam << '\n';
        delete cmesh;
        delete gmesh;
    }
    // ── 2. Plate in uniaxial tension ──────────────────────────────────────
    {
        TPZGeoMesh *gmesh = CreateGMesh(plateLength, plateHeight, 4, 2);
        const int type[4] = {3, 1, 1, 3};                  // roller, traction, free, roller
        const REAL val[4][2] = {{0., 1.}, {plateTraction, 0.}, {0., 0.}, {1., 0.}};
        TPZCompMesh *cmesh = CreateCMesh(gmesh, 1, 0., type, val);
        Solve(cmesh);
        const auto u = ValueAt(cmesh, plateLength, plateHeight, "Displacement");
        const REAL sx = ValueAt(cmesh, 1., 0.5, "SigmaX")[0];
        report << "plate: corner ux = " << u[0] << " (exact " << plateTraction * plateLength / youngModulus
               << "), uy = " << u[1] << " (exact " << -poissonRatio * plateTraction * plateHeight / youngModulus
               << "), SigmaX = " << sx << " (exact " << plateTraction << ")\n";

        // Element areas: TPZGeoEl::Volume() is the measure of the element
        // (area in 2D, length in 1D); skip the boundary elements
        REAL area = 0.;
        for (TPZGeoEl *gel : gmesh->ElementVec()) {
            if (gel && gel->Dimension() == 2) area += gel->Volume();
        }
        // Integral of a post-processing variable over the domain elements
        const std::set<int> domain = {EDomain};
        const TPZVec<STATE> integral = cmesh->Integrate("SigmaX", domain);
        report << "plate: sum of element areas = " << area
               << ", integral of SigmaX = " << integral[0]
               << " (exact " << plateTraction * plateLength * plateHeight << ")\n";
        delete cmesh;
        delete gmesh;
    }
    std::cout << report.str();
    return 0;
}
