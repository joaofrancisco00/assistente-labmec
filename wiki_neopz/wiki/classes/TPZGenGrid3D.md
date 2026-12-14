# TPZGenGrid3D — API card

Generated from `Pre/TPZGenGrid3D.h` — do not edit by hand.

Include: `"TPZGenGrid3D.h"` (in C++ code: `#include "TPZGenGrid3D.h"`)

Public methods (exact declarations from the header):
- `TPZGenGrid3D() = delete`
- `TPZGenGrid3D(const TPZVec<REAL> &minX, const TPZVec<REAL> &maxX, const TPZVec<int> &nelDiv, const MMeshType elType)`
- `TPZGeoMesh *BuildVolumetricElements(const int matIdDomain)`
- `TPZGeoMesh *BuildBoundaryElements(const int matIdZmin, const int matIdXmin, const int matIdYmin, const int matIdXmax, const int matIdYmax, const int matIdZmax)`

Does NOT exist (common mistakes):
- Structured 3D box mesh (`#include "TPZGenGrid3D.h"`): `TPZManVector<REAL,3> minX = {0.,0.,0.}, maxX = {1.,1.,1.}; TPZManVector<int,3> nel = {2,2,2}; TPZGenGrid3D gen(minX, maxX, nel, MMeshType::EHexahedral); TPZGeoMesh *gmesh = gen.BuildVolumetricElements(matId); gmesh = gen.BuildBoundaryElements(idZmin, idXmin, idYmin, idXmax, idYmax, idZmax);` (note the face order: zmin, xmin, ymin, xmax, ymax, zmax; it returns the same mesh). 2x2x2 hexahedra give 8 volume and 24 boundary elements. Other types: `MMeshType::ETetrahedral`, `EPrismatic`, `EPyramidal`.
