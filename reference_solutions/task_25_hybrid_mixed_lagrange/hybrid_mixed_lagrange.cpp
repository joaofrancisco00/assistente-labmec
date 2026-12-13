// hybrid_mixed_lagrange.cpp — Reference solution: hybridized and condensed
// mixed Darcy, the way the LabMeC research codes (Biot, Vugs, subFlow,
// mixed-hybrid-stokes, Iterative-Saddle_Point) build their meshes.
//
//   Domain [0,1]x[0,1] (quadrilaterals), unit permeability, f = 0,
//   pressure 1 on the left side, pressure 0 on the right side,
//   NO FLOW on the bottom and top sides.  Exact solution: p = 1 - x, q = (1, 0).
//
// Shows, in one program:
//  - TPZGeoElBC: boundary elements created by hand on the element sides that
//    have no neighbour (createBoundEls=false), classified by their position;
//  - boundary conditions of the MIXED formulation: type 0 imposes pressure
//    (weakly), type 1 imposes the normal flux. No-flow is a type-1 condition
//    with value 0 on boundary elements: in the plain (non-hybridized) mixed
//    space a side left without a boundary element behaves as p = 0, not as
//    no-flow (in this problem the L2 pressure error goes from 1e-12 to 0.30);
//  - TPZHDivApproxCreator with SetHybridType(HybridizationType::EStandard):
//    the creator splits the flux between elements and inserts the
//    TPZNullMaterialCS / TPZLagrangeMultiplierCS materials of the interfaces;
//  - SetShouldCondense(true): every element is grouped with its interfaces
//    (TPZElementGroup) and statically condensed (TPZCondensedCompEl), so the
//    global system has only the hybrid (interface) unknowns;
//  - exact error with TPZMixedDarcyFlow::SetExactSol + PostProcessError.
// Checked against Pre/TPZHDivApproxCreator.h, Pre/TPZApproxCreator.cpp,
// Mesh/pzgeoelbc.h, Material/TPZNullMaterialCS.h,
// Material/TPZLagrangeMultiplierCS.h, Mesh/pzcondensedcompel.h.

#include "pzgmesh.h"                      // TPZGeoMesh
#include "pzgeoelbc.h"                    // TPZGeoElBC
#include "pzgeoelside.h"                  // TPZGeoElSide
#include "TPZGeoMeshTools.h"              // TPZGeoMeshTools::CreateGeoMeshOnGrid
#include "MMeshType.h"                    // MMeshType::EQuadrilateral
#include "pzcmesh.h"                      // TPZCompMesh
#include "TPZMultiphysicsCompMesh.h"      // TPZMultiphysicsCompMesh
#include "TPZHDivApproxCreator.h"         // TPZHDivApproxCreator, HybridizationType
#include "TPZEnumApproxFamily.h"          // HDivFamily::EHDivStandard
#include "DarcyFlow/TPZMixedDarcyFlow.h"  // TPZMixedDarcyFlow
#include "TPZNullMaterialCS.h"            // TPZNullMaterialCS (inserted by the creator)
#include "TPZLagrangeMultiplierCS.h"      // TPZLagrangeMultiplierCS (inserted by the creator)
#include "pzcondensedcompel.h"            // TPZCondensedCompEl
#include "pzelementgroup.h"               // TPZElementGroup
#include "TPZLinearAnalysis.h"            // TPZLinearAnalysis
#include "TPZSSpStructMatrix.h"           // TPZSSpStructMatrix (Pardiso with MKL)
#include "pzskylstrmatrix.h"              // TPZSkylineStructMatrix (fallback)
#include "pzstepsolver.h"                 // TPZStepSolver
#include "pzmanvector.h"                  // TPZManVector
#include "pzfmatrix.h"                    // TPZFMatrix
#include "pzvec.h"                        // TPZVec
#include <cmath>
#include <iostream>

enum EMatid { ENone, EDomain, EPressureLeft, EPressureRight, ENoFlow };
constexpr int nThreads{4};

// ── Geometric mesh: volume elements + boundary elements by TPZGeoElBC ─────
TPZGeoMesh *CreateGMesh(int nDiv) {
    const TPZManVector<REAL, 3> minX = {0., 0., 0.};
    const TPZManVector<REAL, 3> maxX = {1., 1., 0.};
    const TPZManVector<int, 2> nDivs = {nDiv, nDiv};
    const TPZManVector<int, 1> matIds = {EDomain};   // no boundary elements yet
    TPZGeoMesh *gmesh = TPZGeoMeshTools::CreateGeoMeshOnGrid(
        2, minX, maxX, matIds, nDivs, MMeshType::EQuadrilateral,
        /*createBoundEls=*/false);

    // Loop over a copy of the element count: TPZGeoElBC appends elements
    const int64_t nel = gmesh->NElements();
    for (int64_t iel = 0; iel < nel; ++iel) {
        TPZGeoEl *gel = gmesh->Element(iel);
        if (!gel || gel->Dimension() != 2) continue;
        for (int side = gel->NCornerNodes(); side < gel->NSides() - 1; ++side) {
            TPZGeoElSide gelside(gel, side);
            if (gelside.Neighbour() != gelside) continue;   // inner side
            TPZManVector<REAL, 3> xc(3, 0.);
            gelside.CenterX(xc);
            int matid = ENoFlow;                            // bottom and top
            if (std::abs(xc[0]) < 1.e-10) matid = EPressureLeft;
            else if (std::abs(xc[0] - 1.) < 1.e-10) matid = EPressureRight;
            TPZGeoElBC(gelside, matid);                     // creates the 1D element
        }
    }
    return gmesh;
}

// ── Hybridized + condensed mixed space, built by the creator ──────────────
TPZMultiphysicsCompMesh *CreateCMesh(TPZGeoMesh *gmesh, int pOrder) {
    const int dim = gmesh->Dimension();
    TPZHDivApproxCreator hdivCreator(gmesh);
    hdivCreator.SetProbType(ProblemType::EDarcy);
    hdivCreator.HdivFamily() = HDivFamily::EHDivStandard;
    hdivCreator.SetDefaultOrder(pOrder);
    hdivCreator.SetHybridType(HybridizationType::EStandard);  // Lagrange multipliers
    hdivCreator.SetShouldCondense(true);                     // group + condense

    auto *mat = new TPZMixedDarcyFlow(EDomain, dim);
    mat->SetConstantPermeability(1.);
    mat->SetExactSol(
        [](const TPZVec<REAL> &x, TPZVec<STATE> &p, TPZFMatrix<STATE> &gradp) {
            p[0] = 1. - x[0];
            gradp(0, 0) = -1.; gradp(1, 0) = 0.; gradp(2, 0) = 0.;
        },
        2);
    hdivCreator.InsertMaterialObject(mat);

    TPZFMatrix<STATE> val1(1, 1, 0.);
    TPZManVector<STATE, 1> pLeft = {1.}, pRight = {0.}, noFlow = {0.};
    // type 0 = pressure, type 1 = normal flux (mixed formulation)
    hdivCreator.InsertMaterialObject(mat->CreateBC(mat, EPressureLeft, 0, val1, pLeft));
    hdivCreator.InsertMaterialObject(mat->CreateBC(mat, EPressureRight, 0, val1, pRight));
    hdivCreator.InsertMaterialObject(mat->CreateBC(mat, ENoFlow, 1, val1, noFlow));

    return hdivCreator.CreateApproximationSpace();
}

// What the creator inserted and how many elements were condensed
void PrintMeshSummary(TPZMultiphysicsCompMesh *cmesh) {
    int nNull = 0, nLagrange = 0;
    for (auto &[id, mat] : cmesh->MaterialVec()) {
        if (dynamic_cast<TPZNullMaterialCS<STATE> *>(mat)) ++nNull;
        if (dynamic_cast<TPZLagrangeMultiplierCS<STATE> *>(mat)) ++nLagrange;
    }
    int64_t nCondensed = 0, nGroups = 0;
    for (TPZCompEl *cel : cmesh->ElementVec()) {
        if (!cel) continue;
        if (auto *cond = dynamic_cast<TPZCondensedCompEl *>(cel)) {
            ++nCondensed;
            if (dynamic_cast<TPZElementGroup *>(cond->ReferenceCompEl())) ++nGroups;
        }
    }
    std::cout << "materials: " << cmesh->MaterialVec().size()
              << " (TPZNullMaterialCS: " << nNull
              << ", TPZLagrangeMultiplierCS: " << nLagrange << ")\n"
              << "condensed elements: " << nCondensed
              << " (wrapping a TPZElementGroup: " << nGroups << ")\n";
}

int main() {
    constexpr int pOrder{1};
    TPZGeoMesh *gmesh = CreateGMesh(4);
    TPZMultiphysicsCompMesh *cmesh = CreateCMesh(gmesh, pOrder);
    PrintMeshSummary(cmesh);
    std::cout << "global equations after condensation: " << cmesh->NEquations() << '\n';

    {
        TPZLinearAnalysis an(cmesh);
#ifdef PZ_USING_MKL
        TPZSSpStructMatrix<STATE> strmat(cmesh);
#else
        TPZSkylineStructMatrix<STATE> strmat(cmesh);
#endif
        strmat.SetNumThreads(nThreads);
        an.SetStructuralMatrix(strmat);
        TPZStepSolver<STATE> solver;
        solver.SetDirect(ELDLt);   // the condensed hybrid system is symmetric
        an.SetSolver(solver);
        an.Assemble();
        an.Solve();

        // errors of TPZMixedDarcyFlow: [0] L2 pressure, [1] L2 flux, [2] L2 div(flux)
        TPZManVector<REAL, 5> errors(5, 0.);
        an.PostProcessError(errors, false, std::cout);
        std::cout << "L2 error pressure: " << errors[0]
                  << "  flux: " << errors[1] << '\n';
    }

    const TPZVec<TPZCompMesh *> atomics = cmesh->MeshVector();
    delete cmesh;
    for (auto *m : atomics) delete m;
    delete gmesh;
    return 0;
}
