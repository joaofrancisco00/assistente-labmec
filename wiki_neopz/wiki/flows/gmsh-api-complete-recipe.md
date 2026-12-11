# Complete recipe: create a mesh with the Gmsh API and solve Poisson on it (via .msh file or in memory)

Canonical flow for generating the geometry **programmatically** with the
Gmsh C++ API (`#include <gmsh.h>`, link `-lgmsh`) and solving on it with
NeoPZ. There are two ways to hand the mesh over, and the program does both
and checks that they agree:

- **A) through a `.msh` file** — `gmsh::write` + `TPZGmshReader` (the path
  of most LabMeC projects, usually with a `.geo` script run by the `gmsh`
  command line instead of the API);
- **B) in memory** — `gmsh::model::mesh::getNodes/getElements` copied into a
  `TPZGeoMesh` with `TPZGeoMeshBuilder::InsertNodes/InsertElement` (the
  pattern of `dfnMesh`, the LabMeC project that drives the Gmsh API).

Use this when the user asks for "Gmsh API", "gmsh.h", "generate the mesh in
code", "physical groups", or "without writing a .msh file".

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
4. **Mesh** — `gmsh::model::mesh::generate(2)`.
5. **B) In memory (before `gmsh::finalize()`)** —
   `renumberNodes()` + `renumberElements()` (TPZGeoMeshBuilder uses
   `tag - 1` as the index), `getNodes` → `TPZGeoMeshBuilder::InsertNodes`;
   then for every physical group: `getPhysicalName` → material id,
   `getEntitiesForPhysicalGroup` → `getElements(types, tags, nodes, dim, entity)`
   → `TPZGeoMeshBuilder::InsertElement(gmesh, matId, type, tag, nodes)` (the
   Gmsh type codes 1 line, 2 triangle, 3 quad, 4 tet ... are the ones it
   expects). Finish with `gmesh->BuildConnectivity()`.
6. **A) File** — pin `Mesh.MshFileVersion = 4.1` (TPZGmshReader reads only
   3.x/4.x), `gmsh::write(file)`, then `gmsh::finalize()`.
7. **A) Read with names pinned to material ids** — fill
   `TPZManVector<std::map<std::string,int>,4> names(4)` with
   `names[dim]["name"] = matId` and call `reader.SetDimNamePhysical(names)`
   **before** `GeometricGmshMesh(file)`. Gmsh tags are unique only per
   dimension (tag 1 of dim 1 and tag 1 of dim 2 are different groups), while
   NeoPZ material ids are global — pinning by name avoids the collision.
8. **H1 Poisson** — the usual skeleton (`TPZMatPoisson<STATE>`, BC type 0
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
// The Gmsh API (<gmsh.h>, link -lgmsh) creates the geometry and the PHYSICAL
// GROUPS (with names). Two ways to hand the mesh to NeoPZ:
//   A) write a msh 4.1 file and read it with TPZGmshReader (the usual path);
//   B) keep Gmsh open and copy nodes/elements IN MEMORY with
//      gmsh::model::mesh::getNodes/getElements + TPZGeoMeshBuilder (dfnMesh).
// Both give the same mesh; the program solves Poisson on each and compares.

#include <gmsh.h>                   // Gmsh C++ API (partner library, not NeoPZ)
#include "pzgmesh.h"                // TPZGeoMesh
#include "TPZGmshReader.h"          // TPZGmshReader (reads .msh 3.x and 4.x)
#include "TPZGeoMeshBuilder.h"      // TPZGeoMeshBuilder::InsertNodes/InsertElement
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
#include <vector>

// NeoPZ material ids — chosen by US and pinned on the reader by NAME, so
// they do not depend on the tags Gmsh happened to assign
enum EMatid { ENone, EDomain, EDirichlet, ENeumann };
constexpr int nThreads{4};

void BuildModelWithGmshApi(double h);
void WriteMsh(const std::string &file);
TPZGeoMesh *ReadGMesh(const std::string &file);
TPZGeoMesh *GMeshFromGmshInMemory();
TPZCompMesh *CreateCMesh(TPZGeoMesh *gmesh, int pOrder);
int64_t Solve(TPZGeoMesh *gmesh, const std::string &plotfile);

int main() {
    const std::string file = "square_api.msh";
    gmsh::initialize();
    gmsh::option::setNumber("General.Terminal", 0);  // quiet
    BuildModelWithGmshApi(0.1);

    // B) in memory: while the Gmsh model is still alive
    TPZGeoMesh *gmeshMem = GMeshFromGmshInMemory();
    // A) through a file
    WriteMsh(file);
    gmsh::finalize();
    TPZGeoMesh *gmeshFile = ReadGMesh(file);

    std::cout << "geometric elements: file " << gmeshFile->NElements()
              << ", memory " << gmeshMem->NElements() << '\n';
    const int64_t neqFile = Solve(gmeshFile, "gmsh_api_file");
    const int64_t neqMem = Solve(gmeshMem, "gmsh_api_memory");
    std::cout << "NEquations: file " << neqFile << ", memory " << neqMem << '\n';
    delete gmeshFile;
    delete gmeshMem;
    return neqFile == neqMem ? 0 : 1;
}

// ── Poisson on a given geometric mesh ────────────────────────────────────
int64_t Solve(TPZGeoMesh *gmesh, const std::string &plotfile) {
    TPZCompMesh *cmesh = CreateCMesh(gmesh, 2);
    const int64_t neq = cmesh->NEquations();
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
    auto vtk = TPZVTKGenerator(cmesh, fields, plotfile, 1);
    vtk.Do();
    delete cmesh;
    return neq;
}

// ── Gmsh API: geometry + physical groups + mesh ───────────────────────────
// (gmsh::initialize() was called by main; gmsh::finalize() comes after use)
void BuildModelWithGmshApi(double h) {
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
}

// ── A) write the .msh ─────────────────────────────────────────────────────
void WriteMsh(const std::string &file) {
    // TPZGmshReader reads msh 3.x/4.x only — pin the version explicitly
    gmsh::option::setNumber("Mesh.MshFileVersion", 4.1);
    gmsh::write(file);
}

// ── B) copy the Gmsh mesh into a TPZGeoMesh in memory ────────────────────
TPZGeoMesh *GMeshFromGmshInMemory() {
    // TPZGeoMeshBuilder uses (tag - 1) as the node/element index: make the
    // tags contiguous 1..N first
    gmsh::model::mesh::renumberNodes();
    gmsh::model::mesh::renumberElements();

    auto *gmesh = new TPZGeoMesh;
    gmesh->SetDimension(2);
    std::vector<std::size_t> nodeTags;
    std::vector<double> coord, param;
    gmsh::model::mesh::getNodes(nodeTags, coord, param);   // all nodes, xyz per node
    TPZGeoMeshBuilder::InsertNodes(gmesh, nodeTags, coord);

    // physical group NAME → our material id (same map as the reader path)
    const std::map<std::string, int> matIdOf = {
        {"domain", EDomain}, {"dirichlet", EDirichlet}, {"neumann", ENeumann}};
    gmsh::vectorpair groups;                     // (dim, physical tag)
    gmsh::model::getPhysicalGroups(groups);
    for (const auto &[dim, tag] : groups) {
        std::string name;
        gmsh::model::getPhysicalName(dim, tag, name);
        int matId = matIdOf.at(name);
        std::vector<int> entities;
        gmsh::model::getEntitiesForPhysicalGroup(dim, tag, entities);
        for (const int entity : entities) {
            std::vector<int> types;
            std::vector<std::vector<std::size_t>> elTags, elNodes;
            gmsh::model::mesh::getElements(types, elTags, elNodes, dim, entity);
            for (std::size_t t = 0; t < types.size(); t++) {
                int type = types[t];   // Gmsh type code: 1 line, 2 triangle, 3 quad, ...
                const int nnodes = TPZGeoMeshBuilder::GetNumberofNodes(type);
                for (std::size_t e = 0; e < elTags[t].size(); e++) {
                    int elId = static_cast<int>(elTags[t][e]);
                    std::vector<int> nodes(elNodes[t].begin() + e * nnodes,
                                           elNodes[t].begin() + (e + 1) * nnodes);
                    TPZGeoMeshBuilder::InsertElement(gmesh, matId, type, elId, nodes);
                }
            }
        }
    }
    gmesh->BuildConnectivity();   // neighbours: required before building a cmesh
    return gmesh;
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
  is none: call the Gmsh API directly and read the file with `TPZGmshReader`
  or copy the arrays with `TPZGeoMeshBuilder`.
- **In memory without renumbering** — Gmsh tags may have gaps;
  `TPZGeoMeshBuilder` indexes by `tag - 1` and the mesh gets holes or
  out-of-range writes.
- **Calling `getNodes` after `gmsh::finalize()`** — the model is gone.
- **Forgetting `BuildConnectivity()`** after the in-memory copy — the
  computational mesh has no neighbour information.
