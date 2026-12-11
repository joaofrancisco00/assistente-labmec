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
