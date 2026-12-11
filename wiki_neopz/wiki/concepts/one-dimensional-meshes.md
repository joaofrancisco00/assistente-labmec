---
type: concept
status: verified
updated: 2026-12-11
confidence: high
tags:
  - neopz
---

# One-dimensional meshes

`TPZGeoMeshTools::CreateGeoMeshOnGrid` works only for `dim` 2 and 3 (dim 1 stops
with `DebugStop`). For an interval use `CreateGeoMesh1D`:

```cpp
#include "TPZGeoMeshTools.h"
#include "pzgmesh.h"
#include "pzmanvector.h"

enum EMatid { ENone, EDomain, EBCLeft, EBCRight };
// [0, 1] with 10 line elements + one point element at each end
TPZManVector<int, 3> matIds = {EDomain, EBCLeft, EBCRight};
TPZGeoMesh *gmesh = TPZGeoMeshTools::CreateGeoMesh1D(0., 1., 10, matIds, true);
gmesh->SetDimension(1);   // CreateGeoMesh1D leaves Dimension() at -1
```

- `matIds` has 3 entries with boundary elements (domain, left point, right point)
  and 1 entry without them.
- The computational mesh is built as in 2D: `cmesh->SetDimModel(1)`,
  `TPZMatPoisson<STATE>(EDomain, 1)`, one `CreateBC` per end point.
- Building it by hand: `NodeVec().AllocateNewElement()` + `Initialize(coord, *gmesh)`
  for the nodes, `CreateGeoElement(EOned, {i, i+1}, EDomain, index)` for the lines and
  `CreateGeoElement(EPoint, {0}, EBCLeft, index)` for the ends, then
  `BuildConnectivity()`.
- `MMeshType::ENoType` is not a 1D mesh type: never pass it to a mesh generator.

Related: [[TPZGeoMeshTools]] · [[TPZGeoMesh]]
