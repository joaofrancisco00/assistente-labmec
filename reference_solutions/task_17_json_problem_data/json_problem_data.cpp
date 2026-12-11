// json_problem_data.cpp — Reference solution: read the physical data of a
// 2D Darcy (H1) problem from a JSON file with nlohmann::json
//
//   -∇·(K ∇p) = f  in the box of problem.json, BCs listed in problem.json
//
// Pattern of the recent LabMeC projects: a plain `ProblemData` struct is
// filled from JSON ONCE (input validation happens here), and the NeoPZ code
// only reads the struct — never the json object. The input files carry
// // and /* */ comments, so they are parsed with ignore_comments = true.
// (Projects that vendor the single header write #include "json.hpp".)

#include <nlohmann/json.hpp>         // nlohmann::json (partner library, header-only)
#include "pzgmesh.h"                 // TPZGeoMesh
#include "TPZGeoMeshTools.h"         // TPZGeoMeshTools::CreateGeoMeshOnGrid
#include "MMeshType.h"               // MMeshType::EQuadrilateral
#include "pzcmesh.h"                 // TPZCompMesh
#include "DarcyFlow/TPZDarcyFlow.h"  // TPZDarcyFlow (H1 Darcy)
#include "TPZLinearAnalysis.h"       // TPZLinearAnalysis
#include "pzskylstrmatrix.h"         // TPZSkylineStructMatrix
#include "pzstepsolver.h"            // TPZStepSolver
#include "pzmanvector.h"             // TPZManVector
#include "pzfmatrix.h"               // TPZFMatrix
#include "TPZVTKGenerator.h"         // TPZVTKGenerator
#include <fstream>
#include <initializer_list>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

using json = nlohmann::json;

struct BoundaryData {
    std::string name;
    int matId{0};
    int type{0};        // NeoPZ BC type: 0 = Dirichlet, 1 = Neumann
    double value{0.};
};

struct ProblemData {
    std::vector<int> nDivs;
    std::vector<double> minX, maxX;   // ALWAYS 3 coordinates (NeoPZ requirement)
    int pOrder{1};
    int domainId{1};
    double permeability{1.}, source{0.};
    std::vector<BoundaryData> boundaries;
    std::string vtkFile{"solution"};
    int vtkResolution{0};
};

// from_json: nlohmann calls it for j.get<BoundaryData>() — .at() throws a
// json::out_of_range with the missing key name (better than a silent default)
void from_json(const json &j, BoundaryData &bc) {
    bc.name = j.at("name").get<std::string>();
    bc.matId = j.at("matId").get<int>();
    const auto type = j.at("type").get<std::string>();
    if (type == "dirichlet") bc.type = 0;
    else if (type == "neumann") bc.type = 1;
    else throw std::runtime_error("unknown BC type '" + type + "' in " + bc.name);
    bc.value = j.at("value").get<double>();
}

// LabMeC-style check of the mandatory keys before reading anything
void RequireKeys(const json &j, std::initializer_list<const char *> keys, const std::string &where) {
    for (const char *key : keys) {
        if (j.find(key) == j.end())
            throw std::runtime_error("missing key '" + std::string(key) + "' in " + where);
    }
}

ProblemData ReadProblemData(const std::string &file) {
    std::ifstream in(file);
    if (!in) throw std::runtime_error("cannot open " + file);
    // parse(input, callback, allow_exceptions, ignore_comments): plain
    // json::parse(in) throws parse_error at the first // comment
    const json j = json::parse(in, nullptr, /*allow_exceptions=*/true, /*ignore_comments=*/true);
    RequireKeys(j, {"mesh", "domain", "boundaries"}, file);

    ProblemData data;
    data.nDivs = j.at("mesh").at("nDivs").get<std::vector<int>>();
    data.minX = j.at("mesh").at("minX").get<std::vector<double>>();
    data.maxX = j.at("mesh").at("maxX").get<std::vector<double>>();
    if (data.minX.size() != 3 || data.maxX.size() != 3)
        throw std::runtime_error("minX/maxX need 3 coordinates, even in 2D");
    data.pOrder = j.value("pOrder", 1);          // optional key with default
    const auto &dom = j.at("domain");
    data.domainId = dom.at("matId").get<int>();
    data.permeability = dom.at("permeability").get<double>();
    data.source = dom.value("source", 0.);
    data.boundaries = j.at("boundaries").get<std::vector<BoundaryData>>();
    if (j.contains("output")) {
        data.vtkFile = j["output"].value("vtkFile", data.vtkFile);
        data.vtkResolution = j["output"].value("vtkResolution", 0);
    }
    return data;
}

TPZGeoMesh *CreateGMesh(const ProblemData &data);
TPZCompMesh *CreateCMesh(TPZGeoMesh *gmesh, const ProblemData &data);

int main(int argc, char *argv[]) {
    const std::string file = (argc > 1) ? argv[1] : "problem.json";
    ProblemData data;
    try {
        data = ReadProblemData(file);
    } catch (const std::exception &e) {   // json::exception derives from std::exception
        std::cerr << "invalid input " << file << ": " << e.what() << '\n';
        return 1;
    }

    TPZGeoMesh *gmesh = CreateGMesh(data);
    TPZCompMesh *cmesh = CreateCMesh(gmesh, data);
    std::cout << "NEquations: " << cmesh->NEquations() << '\n';

    TPZLinearAnalysis an(cmesh);
    TPZSkylineStructMatrix<STATE> strmat(cmesh);
    an.SetStructuralMatrix(strmat);
    TPZStepSolver<STATE> solver;
    solver.SetDirect(ELDLt);
    an.SetSolver(solver);
    an.Assemble();
    an.Solve();

    TPZVec<std::string> fields = {"Pressure", "Flux"};
    auto vtk = TPZVTKGenerator(cmesh, fields, data.vtkFile, data.vtkResolution);
    vtk.Do();

    // results back to JSON (e.g. for a Python post-processing script)
    json summary = {{"nEquations", cmesh->NEquations()}, {"vtk", data.vtkFile + ".0.vtk"}};
    std::ofstream("summary.json") << summary.dump(2) << '\n';

    delete cmesh;
    delete gmesh;
    return 0;
}

// ── Geometric mesh from the JSON data ─────────────────────────────────────
TPZGeoMesh *CreateGMesh(const ProblemData &data) {
    constexpr int dim{2};
    const TPZManVector<REAL, 3> minX = {data.minX[0], data.minX[1], data.minX[2]};
    const TPZManVector<REAL, 3> maxX = {data.maxX[0], data.maxX[1], data.maxX[2]};
    const TPZManVector<int, 2> nDivs = {data.nDivs[0], data.nDivs[1]};
    // CreateGeoMeshOnGrid in 2D: domain + 4 sides in the order
    // bottom, right, top, left — map each side by its NAME in the JSON
    TPZManVector<int, 5> matIds = {data.domainId, 0, 0, 0, 0};
    const char *sides[] = {"bottom", "right", "top", "left"};
    for (int s = 0; s < 4; s++) {
        for (const auto &bc : data.boundaries) {
            if (bc.name == sides[s]) matIds[s + 1] = bc.matId;
        }
        if (matIds[s + 1] == 0)
            throw std::runtime_error(std::string("no boundary named ") + sides[s]);
    }
    return TPZGeoMeshTools::CreateGeoMeshOnGrid(dim, minX, maxX, matIds, nDivs,
                                                MMeshType::EQuadrilateral, true);
}

// ── Computational mesh: material + one BC per JSON entry ─────────────────
TPZCompMesh *CreateCMesh(TPZGeoMesh *gmesh, const ProblemData &data) {
    const int dim = gmesh->Dimension();
    auto *cmesh = new TPZCompMesh(gmesh);
    cmesh->SetDimModel(dim);
    cmesh->SetDefaultOrder(data.pOrder);
    cmesh->SetAllCreateFunctionsContinuous();

    auto *mat = new TPZDarcyFlow(data.domainId, dim);
    mat->SetConstantPermeability(data.permeability);
    const double f = data.source;   // capture by VALUE: data may not outlive the mesh
    mat->SetForcingFunction(
        [f](const TPZVec<REAL> &, TPZVec<STATE> &res) { res[0] = f; }, data.pOrder);
    cmesh->InsertMaterialObject(mat);

    for (const auto &bc : data.boundaries) {
        TPZFMatrix<STATE> val1(1, 1, 0.);
        TPZManVector<STATE, 1> val2 = {bc.value};
        cmesh->InsertMaterialObject(mat->CreateBC(mat, bc.matId, bc.type, val1, val2));
    }
    cmesh->AutoBuild();
    return cmesh;
}
