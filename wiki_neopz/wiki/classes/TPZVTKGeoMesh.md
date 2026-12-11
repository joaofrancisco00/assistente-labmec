# TPZVTKGeoMesh — API card

Generated from `Post/TPZVTKGeoMesh.h` — do not edit by hand.

Include: `"TPZVTKGeoMesh.h"` (in C++ code: `#include "TPZVTKGeoMesh.h"`)

Public methods (exact declarations from the header):
- `static void PrintGMeshVTK(TPZGeoMesh *gmesh, std::ofstream &file, bool matColor = true, bool dimension = false)`
- `static void PrintGMeshVTK(TPZAutoPointer<TPZGeoMesh> gmesh, std::ofstream &file, bool matColor = true, bool dimension = false)`
- `static void PrintCMeshVTK(TPZCompMesh *cmesh, std::ofstream &file, bool matColor = true)`
- `static void PrintCMeshVTK(TPZGeoMesh *gmesh, std::ofstream &file, bool matColor = true)`
- `static void PrintGMeshVTK(TPZGeoMesh *gmesh, std::ofstream &file, TPZVec<int> &elData, const std::string name = "eldata", bool finestmesh = false)`
- `static void PrintGMeshVTK(TPZGeoMesh *gmesh, std::ofstream &file, TPZVec<int64_t> &elData, const std::string name = "eldata", bool finestmesh = true)`
- `static void PrintGMeshVTK(TPZGeoMesh *gmesh, std::ofstream &file, TPZVec<REAL> &elData, bool finestmesh = false)`
- `static void PrintCMeshVTK(TPZCompMesh *cmesh, std::ofstream &file, TPZVec<REAL> &elData, std::string dataName)`
- `static void PrintGMeshVTK(TPZGeoMesh *gmesh, char *filename, TPZChunkVector<int> &elData, bool finestmesh = false)`
- `static void PrintGMeshVTK(TPZGeoMesh *gmesh, char *filename, TPZVec<REAL> &elData, bool finestmesh = false)`
- `static void PrintGMeshVTK(TPZGeoMesh *gmesh, char *filename, TPZVec<TPZVec<REAL> > &elData, bool finestmesh = false)`
- `static void PrintGMeshVTK(TPZGeoMesh *gmesh, const char *filename, int var)`
- `static void PrintGMeshVTKneighbour_material(TPZGeoMesh *gmesh, std::ofstream &file, int neighMaterial, bool matColor = false)`
- `static void PrintGMeshVTKneighbourhood(TPZGeoMesh * gmesh, int64_t elIndex, std::ofstream &file)`
- `static void PrintGMeshVTK(TPZGeoMesh * gmesh, std::set<int64_t> & elIndex, std::ofstream &file)`
- `static void SetMaterialVTK(TPZGeoEl * gel, int mat)`
- `static void PrintGMeshVTKmy_material(TPZGeoMesh *gmesh, std::ofstream &file, std::set<int> myMaterial, bool matColor = true, bool dimension = false)`
- `static void PrintPOrderPoints(TPZCompMesh &cmesh,std::set<int> dimensions, std::ofstream &outfile)`

Does NOT exist (common mistakes):
- Exports a `TPZGeoMesh *` (geometric mesh) to VTK: `std::ofstream out("gmesh.vtk"); TPZVTKGeoMesh::PrintGMeshVTK(gmesh, out, true);`.
- NEVER pass a `TPZGeoMesh *` to `TPZVTKGenerator` (`TPZVTKGenerator` is only for `TPZCompMesh *` solutions).
