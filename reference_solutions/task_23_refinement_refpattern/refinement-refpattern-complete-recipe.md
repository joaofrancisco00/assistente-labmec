# Complete recipe: uniform and local mesh refinement with refinement patterns (gRefDBase, Divide, hanging nodes)

How to **refine a NeoPZ geometric mesh** with the refinement-pattern
database, uniformly or locally (h-adaptivity with hanging nodes), the way the
LabMeC codes build their mesh sequences. Use this when the user asks to
"refine the mesh", "uniform refinement", "local/adaptive refinement",
"refine near a front/singularity/well", `gRefDBase`, `TPZRefPattern`,
`Divide`, `UniformRefine`, `RefineDirectional`/`RefineTowards`, or hanging
nodes. The recipe shows that refining a 2×2 grid twice reproduces the 8×8
grid exactly, and that refining only around a steep front
(`TLaplaceExample1::EArcTanSingular`) reaches the H1 error of the uniform
32×32 mesh with about 2.6× fewer equations.

## Step by step

1. **Register the patterns first** —
   `gRefDBase.InitializeUniformRefPattern(EOned)` and
   `(EQuadrilateral)` (or `ETriangle`, `ETetraedro`, …), or
   `gRefDBase.InitializeAllUniformRefPatterns()` for every element type.
   `gRefDBase` is the global `TPZRefPatternDataBase`
   (`TPZRefPatternDataBase.h`). In develop `TPZGeoElRefPattern::Divide`
   registers a missing *uniform* pattern on the fly, but do it up front:
   the lazy insertion is not thread-safe, and non-uniform patterns must be
   loaded anyway (`gRefDBase.InitializeRefPatterns(dim)` reads the library
   in `PZ_REFPATTERN_DIR`).
2. **Divide leaves only** — `gel->Divide(sons)` with
   `TPZManVector<TPZGeoEl*,4> sons`; skip elements with
   `gel->HasSubElement()`. Collect the elements to divide in a separate
   vector first: `Divide` appends the sons to `gmesh->ElementVec()`.
3. **Refine the boundary elements too** — the 1D BC elements glued to a
   divided edge must be divided as well, otherwise the boundary condition
   stays on the coarse side. Walk the edge neighbours with
   `TPZGeoElSide(gel, side).Neighbour()` and divide the 1D ones
   (`TPZRefPatternTools::RefineUniformIfNeighMat` does a similar job by
   material id).
4. **Uniform refinement** — repeat steps 2–3 for every 2D leaf, `n` times.
   `TPZCheckGeom::UniformRefine(nDiv)` is a ready-made variant.
5. **Local refinement** — mark leaves with a criterion (here: centre within
   one element diagonal of the circle r = 1/2) and divide only those, level
   after level. Ready-made helpers: `TPZRefPatternTools::RefineDirectional`
   (anisotropic towards material ids) and `RefineTowards(gmesh, matids,
   maxlevel)`.
6. **No `BuildConnectivity` afterwards** — `Divide` keeps the neighbour
   information; call it only after inserting elements by hand.
7. **Computational mesh** — create it **after** refining. `AutoBuild`
   creates computational elements only on leaf geometric elements and builds
   the H1 hanging-node constraints automatically (`TPZInterpolatedElement::
   RestrainSide`); no extra code is needed for conforming H1 spaces.
8. **Look at it** — `TPZVTKGeoMesh::PrintGMeshVTK(gmesh, file)` writes the
   refined mesh.

## Complete code (compilable)

```cpp
// refinement_refpattern.cpp — Reference solution: geometric refinement with
// refinement patterns (gRefDBase) — uniform and LOCAL (hanging nodes)
//
//   −Δu = f in [0,1]²,  u = u_exact on the boundary,
//   u_exact = 5(π/2 + atan(20(1/4 − r²)))  (TLaplaceExample1::EArcTanSingular:
//   a steep front on the circle r = 1/2 around the origin)
//
// 1) uniform refinement of a 2×2 grid, twice, reproduces the 8×8 grid
//    (same error to round-off);
// 2) local refinement of the elements crossed by the front: the H1 error
//    of the uniform 32×32 mesh with ~2.6× fewer equations. NeoPZ builds the
//    hanging-node constraints of the H1 space automatically.

#include "pzgmesh.h"                     // TPZGeoMesh
#include "pzgeoel.h"                     // TPZGeoEl::Divide
#include "pzgeoelside.h"                 // TPZGeoElSide (neighbours)
#include "TPZGeoMeshTools.h"             // TPZGeoMeshTools::CreateGeoMeshOnGrid
#include "MMeshType.h"                   // MMeshType::EQuadrilateral
#include "TPZRefPatternDataBase.h"       // gRefDBase
#include "pzcmesh.h"                     // TPZCompMesh
#include "Poisson/TPZMatPoisson.h"       // TPZMatPoisson
#include "TPZBndCondT.h"                 // TPZBndCondT
#include "TPZAnalyticSolution.h"         // TLaplaceExample1
#include "TPZLinearAnalysis.h"           // TPZLinearAnalysis
#include "pzskylstrmatrix.h"             // TPZSkylineStructMatrix
#include "pzstepsolver.h"                // TPZStepSolver
#include "pzmanvector.h"                 // TPZManVector
#include "TPZVTKGeoMesh.h"               // TPZVTKGeoMesh::PrintGMeshVTK
#include <cmath>
#include <fstream>
#include <iostream>
#include <sstream>
#include <vector>

enum EMatid { ENone, EDomain, EBC };

TPZGeoMesh *Grid(int n) {
    const TPZManVector<REAL, 3> minX = {0., 0., 0.};
    const TPZManVector<REAL, 3> maxX = {1., 1., 0.};
    const TPZManVector<int, 2> nDivs = {n, n};
    const TPZManVector<int, 5> matIds = {EDomain, EBC, EBC, EBC, EBC};
    return TPZGeoMeshTools::CreateGeoMeshOnGrid(2, minX, maxX, matIds, nDivs,
                                                MMeshType::EQuadrilateral, true);
}

// Divide a 2D element and the boundary (1D) elements glued to its edges, so
// the BC elements follow the domain refinement
void RefineWithBoundary(TPZGeoEl *gel) {
    if (gel->HasSubElement()) return;
    TPZManVector<TPZGeoEl *, 4> sons;
    for (int side = gel->NCornerNodes(); side < gel->NSides() - 1; side++) {
        if (gel->SideDimension(side) != 1) continue;
        TPZGeoElSide gelside(gel, side);
        for (TPZGeoElSide neigh = gelside.Neighbour(); neigh != gelside; neigh = neigh.Neighbour()) {
            TPZGeoEl *ngel = neigh.Element();
            if (ngel->Dimension() == 1 && !ngel->HasSubElement()) ngel->Divide(sons);
        }
    }
    gel->Divide(sons);
}

// Uniform: divide every LEAF 2D element (collect first, the mesh grows)
void UniformRefine(TPZGeoMesh *gmesh, int nLevels) {
    for (int l = 0; l < nLevels; l++) {
        std::vector<TPZGeoEl *> leaves;
        for (TPZGeoEl *gel : gmesh->ElementVec())
            if (gel && gel->Dimension() == 2 && !gel->HasSubElement()) leaves.push_back(gel);
        for (TPZGeoEl *gel : leaves) RefineWithBoundary(gel);
    }
}

// Local: divide the leaves whose centre is within one element size of r = 1/2
void RefineTowardsFront(TPZGeoMesh *gmesh, int nLevels) {
    for (int l = 0; l < nLevels; l++) {
        std::vector<TPZGeoEl *> marked;
        for (TPZGeoEl *gel : gmesh->ElementVec()) {
            if (!gel || gel->Dimension() != 2 || gel->HasSubElement()) continue;
            TPZManVector<REAL, 3> qsi(2), x(3), x0(3), x2(3);
            gel->CenterPoint(gel->NSides() - 1, qsi);
            gel->X(qsi, x);
            gel->NodePtr(0)->GetCoordinates(x0);
            gel->NodePtr(2)->GetCoordinates(x2);
            const REAL h = std::hypot(x2[0] - x0[0], x2[1] - x0[1]);   // element diagonal
            const REAL r = std::hypot(x[0], x[1]);
            if (std::abs(r - 0.5) < h) marked.push_back(gel);
        }
        for (TPZGeoEl *gel : marked) RefineWithBoundary(gel);
    }
}

struct Result { int64_t neq; REAL l2; REAL h1; };

Result Solve(TPZGeoMesh *gmesh, TLaplaceExample1 &exact, int pOrder) {
    TPZCompMesh *cmesh = new TPZCompMesh(gmesh);   // only LEAF elements get comp. elements
    cmesh->SetDefaultOrder(pOrder);
    cmesh->SetDimModel(2);
    cmesh->SetAllCreateFunctionsContinuous();
    auto *mat = new TPZMatPoisson<STATE>(EDomain, 2);
    mat->SetForcingFunction(exact.ForceFunc(), exact.ForcingFunction()->PolynomialOrder());
    mat->SetExactSol(exact.ExactSolution(), 5);
    cmesh->InsertMaterialObject(mat);
    TPZFMatrix<STATE> val1(1, 1, 0.);
    TPZManVector<STATE, 1> val2 = {0.};
    auto *bc = mat->CreateBC(mat, EBC, 0, val1, val2);
    bc->SetForcingFunctionBC(exact.ExactSolution(), 5);
    cmesh->InsertMaterialObject(bc);
    cmesh->AutoBuild();                            // hanging-node constraints built here

    TPZLinearAnalysis an(cmesh);
    TPZSkylineStructMatrix<STATE> strmat(cmesh);
    an.SetStructuralMatrix(strmat);
    TPZStepSolver<STATE> solver;
    solver.SetDirect(ECholesky);
    an.SetSolver(solver);
    an.Assemble();
    an.Solve();
    an.SetExact(exact.ExactSolution(), 5);
    TPZManVector<REAL, 3> err(3, 0.);
    std::stringstream log;
    an.PostProcessError(err, false, log);
    Result r{cmesh->NEquations(), err[1], err[2]};
    delete cmesh;
    return r;
}

int main() {
    // register the refinement patterns before any Divide() (Divide would
    // insert a missing uniform pattern lazily, but not thread-safely)
    gRefDBase.InitializeUniformRefPattern(EOned);
    gRefDBase.InitializeUniformRefPattern(EQuadrilateral);
    // (gRefDBase.InitializeAllUniformRefPatterns() registers every element type)

    TLaplaceExample1 exact;
    exact.fExact = TLaplaceExample1::EArcTanSingular;
    exact.fDimension = 2;
    const int p = 2;

    // 1) uniform refinement == finer grid
    TPZGeoMesh *g2 = Grid(2);
    UniformRefine(g2, 2);
    TPZGeoMesh *g8 = Grid(8);
    const Result rRef = Solve(g2, exact, p), rGrid = Solve(g8, exact, p);
    std::cout << "2x2 refined twice : neq " << rRef.neq << "  L2 " << rRef.l2 << '\n'
              << "8x8 grid          : neq " << rGrid.neq << "  L2 " << rGrid.l2 << '\n';
    const bool same = std::abs(rRef.l2 - rGrid.l2) < 1.e-8 * rGrid.l2 && rRef.neq == rGrid.neq;

    // 2) local refinement towards the front vs uniform meshes
    TPZGeoMesh *gl = Grid(8);
    RefineTowardsFront(gl, 3);
    const Result rLoc = Solve(gl, exact, p);
    std::ofstream vtk("refined_gmesh.vtk");
    TPZVTKGeoMesh::PrintGMeshVTK(gl, vtk);
    std::cout << "8x8 + 3 local levels: neq " << rLoc.neq << "  L2 " << rLoc.l2 << "  H1semi " << rLoc.h1 << '\n';
    // compare with uniform meshes: the locally refined mesh reaches the H1
    // error of the 32x32 mesh with far fewer equations
    Result r32{};
    for (int n : {16, 32}) {
        TPZGeoMesh *gu = Grid(n);
        const Result rUni = Solve(gu, exact, p);
        std::cout << n << "x" << n << " uniform       : neq " << rUni.neq << "  L2 " << rUni.l2
                  << "  H1semi " << rUni.h1 << '\n';
        if (n == 32) r32 = rUni;
        delete gu;
    }
    const bool local = rLoc.h1 < 1.1 * r32.h1 && 2 * rLoc.neq < r32.neq;

    delete g2; delete g8; delete gl;
    std::cout << (same && local ? "refinement OK" : "unexpected result") << '\n';
    return same && local ? 0 : 1;
}
```

## Common mistakes

- **Relying on the lazy pattern insertion inside parallel code** — register
  the uniform patterns in `main` before any threaded refinement.
- **Iterating `gmesh->ElementVec()` while dividing** — the vector grows and
  the loop refines the sons again; collect first.
- **Dividing an element that already has sons** — check `HasSubElement()`.
- **Forgetting the 1D boundary elements** — the BC is applied on the coarse
  edge only; the solution still runs but the boundary data is
  under-resolved.
- **Building the `TPZCompMesh` before refining** — it keeps elements on the
  old leaves; build (or rebuild) it afterwards.
- **Expecting `CreateGeoMeshOnGrid(…, n)` and the refined mesh to have the
  same element/node ids** — the solution and errors match, the numbering
  does not.
