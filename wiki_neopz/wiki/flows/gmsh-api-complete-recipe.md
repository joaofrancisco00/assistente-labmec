# Complete recipe: create a mesh with the Gmsh API and solve Poisson with TPZGmshReader

Canonical flow for generating the geometry **programmatically** with the
Gmsh C++ API (`#include <gmsh.h>`, link `-lgmsh`) and solving on it with
NeoPZ. The `.msh` file is the interface: NeoPZ has **no** binding to the Gmsh
API — `TPZGmshReader` only reads files. Use this when the user asks for
"Gmsh API", "gmsh.h", "generate the mesh in code", "physical groups".

## Step by step

1. **Gmsh session** — `gmsh::initialize()` … `gmsh::finalize()`; quiet output
   with `gmsh::option::setNumber("General.Terminal", 0)`.
2. **Geometry** — `gmsh::model::geo::addPoint/addLine/addCurveLoop/addPlaneSurface`
   (or the `occ` kernel), then **`gmsh::model::geo::synchronize()`** before
   any physical group: without it the entities do not exist in the model yet.
3. **Physical groups** — `addPhysicalGroup(dim, {tags})` +
   `setPhysicalName(dim, tag, "name")` for the domain (dim 2) **and for every
   boundary** (dim 1). Gmsh only saves elements that belong to a physical
   group: a boundary without one never reaches NeoPZ and its BC does nothing.
4. **Mesh + file** — `gmsh::model::mesh::generate(2)`, pin
   `Mesh.MshFileVersion = 4.1` (TPZGmshReader reads only 3.x/4.x) and
   `gmsh::write(file)`.
5. **Read with names pinned to material ids** — fill
   `TPZManVector<std::map<std::string,int>,4> names(4)` with
   `names[dim]["name"] = matId` and call `reader.SetDimNamePhysical(names)`
   **before** `GeometricGmshMesh(file)`. Gmsh tags are unique only per
   dimension (tag 1 of dim 1 and tag 1 of dim 2 are different groups), while
   NeoPZ material ids are global — pinning by name avoids the collision.
6. **H1 Poisson** — the usual skeleton (`TPZMatPoisson<STATE>`, BC type 0
   on `"dirichlet"`, type 1 on `"neumann"`, `AutoBuild`, skyline + `ELDLt`).

## How to build

```cmake
find_path(GMSH_INCLUDE_DIR gmsh.h)
find_library(GMSH_LIBRARY NAMES gmsh libgmsh)
target_link_libraries(app PRIVATE NeoPZ::pz ${GMSH_LIBRARY})
target_include_directories(app PRIVATE ${PZ_INCLUDE_DIRS} ${GMSH_INCLUDE_DIR})
```

Packages: MSYS2 `mingw-w64-ucrt-x86_64-gmsh`, Ubuntu `libgmsh-dev`,
Homebrew `gmsh` (or the official SDK zip + `-DCMAKE_PREFIX_PATH=<sdk>`).
On Windows `gmsh.dll` must be on `PATH` when the program runs.

### Same mesh from Python

```python
import gmsh                     # pip install gmsh
gmsh.initialize()
gmsh.model.add("square")
s = gmsh.model.occ.addRectangle(0, 0, 0, 1, 1)
gmsh.model.occ.synchronize()
gmsh.model.setPhysicalName(2, gmsh.model.addPhysicalGroup(2, [s]), "domain")
curves = [c for _, c in gmsh.model.getBoundary([(2, s)], oriented=False)]
gmsh.model.setPhysicalName(1, gmsh.model.addPhysicalGroup(1, curves), "dirichlet")
gmsh.option.setNumber("Mesh.MeshSizeMax", 0.1)
gmsh.model.mesh.generate(2)
gmsh.option.setNumber("Mesh.MshFileVersion", 4.1)
gmsh.write("square_api.msh")
gmsh.finalize()
```

## Complete code (compilable)

```cpp
// gmsh_api.cpp — Reference solution: build a mesh with the Gmsh C++ API,
// read it with TPZGmshReader and solve 2D Poisson on it
//
//   -∇²u = 1 in [0,1]×[0,1],  u = 0 on bottom/right/top,  ∂u/∂n = 0 on left
//
// The Gmsh API (<gmsh.h>, link -lgmsh) creates the geometry, the PHYSICAL
// GROUPS (with names) and writes a msh 4.1 file; NeoPZ never talks to the
// Gmsh API directly — the .msh file is the interface between the two.

#include <gmsh.h>                   // Gmsh C++ API (partner library, not NeoPZ)
#include "pzgmesh.h"                // TPZGeoMesh
#include "TPZGmshReader.h"          // TPZGmshReader (reads .msh 3.x and 4.x)
#include "pzcmesh.h"                // TPZCompMesh
#include "Poisson/TPZMatPoisson.h"  // TPZMatPoisson<STATE>
#include "TPZLinearAnalysis.h"      // TPZLinearAnalysis
#include "pzskylstrmatrix.h"        // TPZSkylineStructMatrix
#include "pzstepsolver.h"           // TPZStepSolver
#include "pzmanvector.h"            // TPZManVector
#include "pzfmatrix.h"              // TPZFMatrix
#include "TPZVTKGenerator.h"        // TPZVTKGenerator
#include <iostream>
#include <map>
#include <string>

// NeoPZ material ids — chosen by US and pinned on the reader by NAME, so
// they do not depend on the tags Gmsh happened to assign
enum EMatid { ENone, EDomain, EDirichlet, ENeumann };
constexpr int nThreads{4};

void CreateMshWithGmshApi(const std::string &file, double h);
TPZGeoMesh *ReadGMesh(const std::string &file);
TPZCompMesh *CreateCMesh(TPZGeoMesh *gmesh, int pOrder);

int main() {
    const std::string file = "square_api.msh";
    CreateMshWithGmshApi(file, 0.1);

    TPZGeoMesh *gmesh = ReadGMesh(file);
    std::cout << "geometric elements: " << gmesh->NElements() << '\n';
    TPZCompMesh *cmesh = CreateCMesh(gmesh, 2);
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

    TPZVec<std::string> fields = {"Solution", "Derivative"};
    auto vtk = TPZVTKGenerator(cmesh, fields, "gmsh_api", 1);
    vtk.Do();

    delete cmesh;
    delete gmesh;
    return 0;
}

// ── Gmsh API: geometry + physical groups + msh 4.1 ────────────────────────
void CreateMshWithGmshApi(const std::string &file, double h) {
    gmsh::initialize();
    gmsh::option::setNumber("General.Terminal", 0);  // quiet
    gmsh::model::add("square");

    const int p1 = gmsh::model::geo::addPoint(0., 0., 0., h);
    const int p2 = gmsh::model::geo::addPoint(1., 0., 0., h);
    const int p3 = gmsh::model::geo::addPoint(1., 1., 0., h);
    const int p4 = gmsh::model::geo::addPoint(0., 1., 0., h);
    const int bottom = gmsh::model::geo::addLine(p1, p2);
    const int right  = gmsh::model::geo::addLine(p2, p3);
    const int top    = gmsh::model::geo::addLine(p3, p4);
    const int left   = gmsh::model::geo::addLine(p4, p1);
    const int loop = gmsh::model::geo::addCurveLoop({bottom, right, top, left});
    const int surf = gmsh::model::geo::addPlaneSurface({loop});
    gmsh::model::geo::synchronize();  // BEFORE creating physical groups

    // Physical groups: ONLY elements inside a physical group are written
    // to the .msh (Mesh.SaveAll = 0). Without the dim-1 groups the reader
    // gets no boundary elements and the BCs silently do nothing.
    const int tagDomain = gmsh::model::addPhysicalGroup(2, {surf});
    gmsh::model::setPhysicalName(2, tagDomain, "domain");
    const int tagDir = gmsh::model::addPhysicalGroup(1, {bottom, right, top});
    gmsh::model::setPhysicalName(1, tagDir, "dirichlet");
    const int tagNeu = gmsh::model::addPhysicalGroup(1, {left});
    gmsh::model::setPhysicalName(1, tagNeu, "neumann");

    gmsh::model::mesh::generate(2);
    // TPZGmshReader reads msh 3.x/4.x only — pin the version explicitly
    gmsh::option::setNumber("Mesh.MshFileVersion", 4.1);
    gmsh::write(file);
    gmsh::finalize();
}

// ── TPZGmshReader with the names pinned to our material ids ──────────────
TPZGeoMesh *ReadGMesh(const std::string &file) {
    TPZGmshReader reader;
    // names[dim][physical name] = NeoPZ material id. Set BEFORE reading:
    // the reader then translates every Gmsh tag to these ids (Gmsh tags
    // are unique only per dimension, NeoPZ material ids are global).
    TPZManVector<std::map<std::string, int>, 4> names(4);
    names[2]["domain"]    = EDomain;
    names[1]["dirichlet"] = EDirichlet;
    names[1]["neumann"]   = ENeumann;
    reader.SetDimNamePhysical(names);
    return reader.GeometricGmshMesh(file);
}

// ── Computational mesh ────────────────────────────────────────────────────
TPZCompMesh *CreateCMesh(TPZGeoMesh *gmesh, int pOrder) {
    const int dim = gmesh->Dimension();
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
    cmesh->InsertMaterialObject(mat->CreateBC(mat, EDirichlet, 0, val1, val2));
    cmesh->InsertMaterialObject(mat->CreateBC(mat, ENeumann, 1, val1, val2));

    cmesh->AutoBuild();
    return cmesh;
}
```

## Common mistakes

- **No physical group on the boundary** — the `.msh` has no line elements,
  `CreateBC` gets no elements and the problem is singular/unconstrained.
- **Physical groups before `synchronize()`** — Gmsh errors "Unknown model
  entity"; with the `occ` kernel use `gmsh::model::occ::synchronize()`.
- **Writing msh 2.2** (`Mesh.MshFileVersion = 2.2`) — `TPZGmshReader` hits
  `DebugStop`; use 4.1.
- **Assuming Gmsh tag == NeoPZ material id** — tags restart per dimension;
  use `SetDimNamePhysical` (before reading) or `GetDimNamePhysical` (after).
- **Calling `SetDimNamePhysical` after `GeometricGmshMesh`** — too late, the
  elements were already created with the file tags.
- **Inventing a NeoPZ wrapper** (`TPZGmshAPI`, `TPZGmshMesher`, ...) — there
  is none: call the Gmsh API directly and read the file with `TPZGmshReader`.
