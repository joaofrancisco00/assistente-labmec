# TPZGeoMeshTools — API card

Generated from `Mesh/TPZGeoMeshTools.h` — do not edit by hand.

Include: `"TPZGeoMeshTools.h"` (in C++ code: `#include "TPZGeoMeshTools.h"`)

Public methods (exact declarations from the header):
- `void DividePyramidsIntoTetra(TPZGeoMesh *gmesh)`
- `TPZGeoMesh * CreateGeoMeshOnGrid(int dim, const TPZVec<REAL>& minX, const TPZVec<REAL>& maxX, const TPZVec<int> &matids, const TPZVec<int> nDivs, MMeshType meshType, bool createBoundEls)`
- `TPZGeoMesh * CreateGeoMesh1D(const REAL minX, const REAL maxX, const int nEls, const TPZVec<int> &matids, bool createBoundEls)`
- `TPZGeoMesh * CreateGeoMeshSingleEl(const MMeshType meshType, const int matid, const bool createBoundEls, const int matidbc = -1)`
- `template<class TGEO> TPZGeoMesh * CreateGeoMeshSingleElT(const int matid, const bool createBoundEls, const int matidbc = -1)`
- `TPZGeoEl* FindElementByMatId(TPZGeoMesh* gmesh, TPZVec<REAL> &x, TPZVec<REAL> & qsi, int64_t & InitialElIndex, const std::set<int>& matids)`
- `TPZGeoEl* FindCloseElement(TPZGeoMesh* gmesh, TPZVec<REAL> &x, int64_t & InitialElIndex, const std::set<int>& matids)`

Does NOT exist (common mistakes):
- 1D mesh on [x0, x1] with n elements: `TPZManVector<int, 3> matIds = {EDomain, EBCLeft, EBCRight}; TPZGeoMesh *gmesh = TPZGeoMeshTools::CreateGeoMesh1D(0., 1., n, matIds, true);` (matids has 3 entries with boundary point elements, 1 without; it leaves `gmesh->Dimension()` at -1, so call `gmesh->SetDimension(1);` or pass the dimension explicitly). NEVER `CreateGeoMeshOnGrid(1, ...)` and NEVER `MMeshType::ENoType`.
- `CreateGeoMeshOnGrid` ONLY supports `dim = 2` or `dim = 3` (calling it with `dim = 1` triggers `DebugStop()` at runtime). For 1D meshes, use `TPZGeoMeshTools::CreateGeoMesh1D(...)` or allocate nodes manually (`gmesh->NodeVec().AllocateNewElement()`) and create `EOned` elements with `gmesh->CreateGeoElement(EOned, nodeIndices, matId, elIndex)`.
