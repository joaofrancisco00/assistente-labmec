---
type: concept
status: verified
updated: 2026-12-11
confidence: high
tags:
  - neopz
---

# Evaluating the solution at an arbitrary physical point

After solving, the value of a field at a physical point x (when you do not know
which element contains it) takes three steps:

1. **Locate the element** with `TPZGeoMesh::FindElement(x, qsi, InitialElIndex, targetDim)`.
   It returns the `TPZGeoEl *` of dimension `targetDim` that contains `x` and fills
   `qsi` with the parametric (master element) coordinates. `InitialElIndex` is an
   `int64_t` passed by reference and MUST be the index of an element of dimension
   `targetDim` (a boundary element as start triggers `DebugStop`).
2. **Go to the computational element** with `gel->Reference()` (`TPZCompEl *`).
3. **Evaluate** with `TPZCompEl::Solution(qsi, var, sol)`, where `var` is the index
   of a post-processing variable: `cel->Material()->VariableIndex("Solution")`.

```cpp
#include "pzgmesh.h"
#include "pzgeoel.h"
#include "pzcompel.h"
#include "TPZMaterial.h"
#include "pzmanvector.h"

// returns u(x); dim is the dimension of the domain elements
STATE ValueAt(TPZGeoMesh *gmesh, TPZManVector<REAL, 3> x, int dim) {
    TPZManVector<REAL, 3> qsi(dim, 0.);
    int64_t start = 0;
    while (gmesh->Element(start)->Dimension() != dim) start++;
    TPZGeoEl *gel = gmesh->FindElement(x, qsi, start, dim);
    TPZCompEl *cel = gel ? gel->Reference() : nullptr;
    if (!cel) return 0.;
    TPZManVector<STATE, 3> sol(1);
    cel->Solution(qsi, cel->Material()->VariableIndex("Solution"), sol);
    return sol[0];
}
```

- `x` always has 3 coordinates, also in 1D and 2D.
- If several computational meshes share the geometric mesh (multiphysics), call
  `cmesh->LoadReferences()` first so `Reference()` points to the right mesh.
- Vector variables (`"Derivative"`, `"Flux"`) need `sol` sized to the number of
  components (`NSolutionVariables(var)`).
- `Locate`, `FindPoint` and `PointLocation` do not exist. Do not interpolate by hand
  with `Shape` and connect indices: `TPZCompEl::Solution` already does it.
- Verified: the 1D Poisson -u'' = 1 gives u(0.5) = 0.125 with this function.

Related: [[TPZGeoMesh]] · [[TPZCompMesh]]
