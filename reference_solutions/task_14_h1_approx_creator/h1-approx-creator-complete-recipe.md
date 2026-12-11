# Complete recipe: 2D Poisson with `TPZH1ApproxCreator`

Complete program building a classic single-space H1 computational mesh for 2D
Poisson (`-∇²u = 1` on `[0,1]²`) using `TPZH1ApproxCreator`.

## Step by step

1. **Geometric mesh** — `TPZGeoMeshTools::CreateGeoMeshOnGrid` with 5 material
   IDs (`EDomain` + 4 `EBC`) and `createBoundEls = true`.
2. **Creator setup** — instantiate `TPZH1ApproxCreator h1Creator(gmesh)`
   (include `"TPZH1ApproxCreator.h"` and `"TPZApproxCreator.h"`), then:
   - **`h1Creator.SetProbType(ProblemType::EDarcy);`** — **mandatory** for
     scalar H1 problems (or `ProblemType::EElastic` for elasticity). Omitting
     `SetProbType` aborts at runtime with `DebugStop("You have to set a proper problem type!")`.
   - `h1Creator.SetHybridType(HybridizationType::ENone);`
   - `h1Creator.SetShouldCondense(false);`
   - `h1Creator.SetDefaultOrder(pOrder);`
3. **Material and BC** — insert both `mat` (`new TPZMatPoisson<STATE>`) and
   `bnd` (`mat->CreateBC(...)`) into `h1Creator.InsertMaterialObject(...)`.
4. **Build mesh** — call `TPZCompMesh *cmesh = h1Creator.CreateClassicH1ApproximationSpace();`
   (no manual `AutoBuild()` needed; `CreateApproximationSpace()` is only for
   hybridized multiphysics H1 spaces).
5. **Solve and VTK** — standard `TPZLinearAnalysis` + `TPZSkylineStructMatrix<STATE>`
   + `ELDLt` + `TPZVTKGenerator`.

## Complete code

```cpp
#include "pzgmesh.h"               // TPZGeoMesh
#include "TPZGeoMeshTools.h"       // TPZGeoMeshTools::CreateGeoMeshOnGrid
#include "MMeshType.h"             // MMeshType::ETriangular
#include "TPZVTKGeoMesh.h"         // TPZVTKGeoMesh::PrintGMeshVTK
#include "pzcmesh.h"               // TPZCompMesh
#include "TPZH1ApproxCreator.h"    // TPZH1ApproxCreator
#include "TPZApproxCreator.h"      // ProblemType, HybridizationType
#include "Poisson/TPZMatPoisson.h" // TPZMatPoisson<STATE>
#include "TPZBndCondT.h"           // TPZBndCondT
#include "TPZLinearAnalysis.h"     // TPZLinearAnalysis
#include "TPZSSpStructMatrix.h"    // TPZSSpStructMatrix (symmetric sparse / MKL Pardiso)
#include "pzskylstrmatrix.h"       // TPZSkylineStructMatrix (portable fallback)
#include "pzstepsolver.h"          // TPZStepSolver
#include "pzmanvector.h"           // TPZManVector
#include "pzfmatrix.h"             // TPZFMatrix
#include "pzvec.h"                 // TPZVec
#include "TPZVTKGenerator.h"       // TPZVTKGenerator
#include <fstream>
#include <iostream>
#include <string>

enum EMatid { ENone, EDomain, EBC };   // material ids: 0 is never used
constexpr int nThreads{4};

int main() {
    constexpr int dim{2};
    constexpr int pOrder{2};

    const TPZManVector<REAL, 3> minX = {0., 0., 0.};
    const TPZManVector<REAL, 3> maxX = {1., 1., 0.};
    const TPZManVector<int, 2> nDivs = {8, 8};
    const TPZManVector<int, 5> matIds = {EDomain, EBC, EBC, EBC, EBC};

    TPZGeoMesh *gmesh = TPZGeoMeshTools::CreateGeoMeshOnGrid(
        dim, minX, maxX, matIds, nDivs, MMeshType::ETriangular, true);
    {
        std::ofstream out("gmesh.vtk");
        TPZVTKGeoMesh::PrintGMeshVTK(gmesh, out);
    }

    TPZH1ApproxCreator h1Creator(gmesh);
    // SetProbType is MANDATORY — omitting it triggers DebugStop at runtime
    h1Creator.SetProbType(ProblemType::EDarcy);
    h1Creator.SetHybridType(HybridizationType::ENone);
    h1Creator.SetShouldCondense(false);
    h1Creator.SetDefaultOrder(pOrder);

    auto *mat = new TPZMatPoisson<STATE>(EDomain, dim);
    mat->SetForcingFunction(
        [](const TPZVec<REAL> &loc, TPZVec<STATE> &result) {
            result[0] = 1.;
        },
        pOrder);
    h1Creator.InsertMaterialObject(mat);

    TPZFMatrix<STATE> val1(1, 1, 0.);
    TPZManVector<STATE, 1> val2 = {0.};
    TPZBndCondT<STATE> *bnd = mat->CreateBC(mat, EBC, 0, val1, val2);
    h1Creator.InsertMaterialObject(bnd);

    // Classic single-space H1 computational mesh (no AutoBuild needed)
    TPZCompMesh *cmesh = h1Creator.CreateClassicH1ApproximationSpace();
    std::cout << "NEquations: " << cmesh->NEquations() << '\n';

    TPZLinearAnalysis an(cmesh);
#ifdef PZ_USING_MKL
    TPZSSpStructMatrix<STATE> strmat(cmesh);
#else
    TPZSkylineStructMatrix<STATE> strmat(cmesh);
#endif
    strmat.SetNumThreads(nThreads);
    an.SetStructuralMatrix(strmat);

    TPZStepSolver<STATE> solver;
    solver.SetDirect(ELDLt);
    an.SetSolver(solver);

    an.Assemble();
    an.Solve();

    TPZVec<std::string> fields = {"Solution", "Derivative"};
    auto vtk = TPZVTKGenerator(cmesh, fields, "h1_approx_creator", 1);
    vtk.SetNThreads(nThreads);
    vtk.Do();

    delete cmesh;
    delete gmesh;
    return 0;
}
```

## Common mistakes

- Omitting `h1Creator.SetProbType(ProblemType::EDarcy)` — causes `DebugStop("You have to set a proper problem type!")`.
- Calling `CreateApproximationSpace()` with `HybridizationType::ENone` — for a standard single-space H1 mesh, call **`CreateClassicH1ApproximationSpace()`**.
