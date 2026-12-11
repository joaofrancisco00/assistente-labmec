# Complete recipe: 2D H(curl) projection (`TPZHCurlProjection`)

Complete program solving a 2D H(curl) projection problem on a triangular mesh
using `SetAllCreateFunctionsHCurl()` and `TPZHCurlProjection<STATE>`.

## Step by step

1. **Geometric mesh** — `TPZGeoMeshTools::CreateGeoMeshOnGrid` on `[0,1]²` with
   `MMeshType::ETriangular` and `createBoundEls = true`.
2. **Material** — `new TPZHCurlProjection<STATE>(EDomain, dim)` (include
   `"Projection/TPZHCurlProjection.h"`).
   - Its `SetForcingFunction` lambda receives `TPZVec<STATE> &res` sized to
     `fDim + fCurlDim`: in **2D**, `res` has **3 entries** (`res[0]`, `res[1]`
     for the 2D vector field and `res[2]` for the scalar z-curl
     `∂Ey/∂x - ∂Ex/∂y`); in **3D**, `res` has **6 entries** (`res[0..2]` for
     the field and `res[3..5]` for the 3D curl).
3. **Boundary condition** — homogeneous tangential Dirichlet BC (`type = 0`)
   via `mat->CreateBC(mat, EBC, 0, val1, val2)`.
4. **H(curl) space** — call `cmesh->SetAllCreateFunctionsHCurl()`,
   `cmesh->AutoBuild()`, `cmesh->AdjustBoundaryElements()`, and
   `cmesh->CleanUpUnconnectedNodes()`.
5. **Solve and VTK** — `TPZLinearAnalysis` + `TPZSkylineStructMatrix<STATE>` +
   `ELDLt`, then `TPZVTKGenerator` exporting `"Solution"` and `"Curl"`.

## Complete code

```cpp
#include "pzgmesh.h"                        // TPZGeoMesh
#include "TPZGeoMeshTools.h"                // TPZGeoMeshTools::CreateGeoMeshOnGrid
#include "MMeshType.h"                      // MMeshType::ETriangular
#include "pzcmesh.h"                        // TPZCompMesh
#include "Projection/TPZHCurlProjection.h"  // TPZHCurlProjection<STATE>
#include "TPZBndCondT.h"                    // TPZBndCondT
#include "TPZLinearAnalysis.h"              // TPZLinearAnalysis
#include "pzskylstrmatrix.h"                // TPZSkylineStructMatrix
#include "pzstepsolver.h"                   // TPZStepSolver
#include "pzmanvector.h"                    // TPZManVector
#include "pzfmatrix.h"                      // TPZFMatrix
#include "pzvec.h"                          // TPZVec
#include "TPZVTKGenerator.h"                // TPZVTKGenerator
#include <iostream>
#include <string>

enum EMatid { ENone, EDomain, EBC };   // material ids: 0 is never used
constexpr int nThreads{4};

int main() {
    constexpr int dim{2};
    constexpr int pOrder{2};

    const TPZManVector<REAL, 3> minX = {0., 0., 0.};
    const TPZManVector<REAL, 3> maxX = {1., 1., 0.};
    const TPZManVector<int, 2> nDivs = {6, 6};
    const TPZManVector<int, 5> matIds = {EDomain, EBC, EBC, EBC, EBC};

    TPZGeoMesh *gmesh = TPZGeoMeshTools::CreateGeoMeshOnGrid(
        dim, minX, maxX, matIds, nDivs, MMeshType::ETriangular, true);

    auto *cmesh = new TPZCompMesh(gmesh);
    cmesh->SetDimModel(dim);
    cmesh->SetDefaultOrder(pOrder);

    auto *mat = new TPZHCurlProjection<STATE>(EDomain, dim);
    // In 2D, TPZHCurlProjection allocates res with fDim + fCurlDim = 3 entries:
    // res[0], res[1] = 2D vector field; res[2] = scalar z-curl (dEy/dx - dEx/dy).
    mat->SetForcingFunction(
        [](const TPZVec<REAL> &x, TPZVec<STATE> &res) {
            res[0] = -x[1];
            res[1] =  x[0];
            res[2] =  2.0;
        },
        pOrder);
    cmesh->InsertMaterialObject(mat);

    // Homogeneous tangential Dirichlet BC (type 0)
    TPZFMatrix<STATE> val1(1, 1, 0.);
    TPZManVector<STATE, 1> val2 = {0.};
    auto *bnd = mat->CreateBC(mat, EBC, 0, val1, val2);
    cmesh->InsertMaterialObject(bnd);

    cmesh->SetAllCreateFunctionsHCurl();
    cmesh->AutoBuild();
    cmesh->AdjustBoundaryElements();
    cmesh->CleanUpUnconnectedNodes();
    std::cout << "NEquations: " << cmesh->NEquations() << '\n';

    TPZLinearAnalysis an(cmesh);
    TPZSkylineStructMatrix<STATE> strmat(cmesh);
    strmat.SetNumThreads(nThreads);
    an.SetStructuralMatrix(strmat);

    TPZStepSolver<STATE> solver;
    solver.SetDirect(ELDLt);
    an.SetSolver(solver);

    an.Assemble();
    an.Solve();

    TPZVec<std::string> fields = {"Solution", "Curl"};
    auto vtk = TPZVTKGenerator(cmesh, fields, "hcurl_projection", 1);
    vtk.SetNThreads(nThreads);
    vtk.Do();

    delete cmesh;
    delete gmesh;
    return 0;
}
```

## Common mistakes

- Writing out-of-bounds entries into `res` (in 2D `res` has 3 entries: `Ex`, `Ey`, `curl_z` — NOT 4 or 2).
- Using `SetAllCreateFunctionsContinuous()` instead of `SetAllCreateFunctionsHCurl()`.
- Omitting `SetForcingFunction` — `TPZHCurlProjection::Contribute` aborts with `DebugStop` if no forcing function is set.
