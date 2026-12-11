---
type: concept
status: verified
updated: 2026-12-11
confidence: high
tags:
  - neopz
---

# Changing the polynomial order of selected elements (p-refinement)

The order of every element comes from `cmesh->SetDefaultOrder(p)` at
`AutoBuild()`. To change the order of SOME elements afterwards, call
`PRefine(newOrder)` on each `TPZInterpolationSpace`, then `cmesh->ExpandSolution()`
once. Hanging orders between neighbours are handled by NeoPZ.

```cpp
#include "pzcmesh.h"
#include "pzgeoel.h"
#include "pzinterpolationspace.h"
#include "pzmanvector.h"

// order 3 in the elements whose center has x > 0.5
for (TPZCompEl *cel : cmesh->ElementVec()) {
    auto *isp = dynamic_cast<TPZInterpolationSpace *>(cel);
    if (!isp || isp->Reference()->Dimension() != cmesh->Dimension()) continue;
    TPZGeoEl *gel = isp->Reference();
    TPZManVector<REAL, 3> qsi(gel->Dimension()), xc(3);
    gel->CenterPoint(gel->NSides() - 1, qsi);   // center in parametric coordinates
    gel->X(qsi, xc);                             // ... mapped to physical coordinates
    if (xc[0] > 0.5) isp->PRefine(3);
}
cmesh->ExpandSolution();
```

- `SetPreferredOrder` only records the order used when connects are created; it
  does not change an element that already exists.
- After `PRefine` the number of equations changes: set the structural matrix and
  solver again (or build a new `TPZLinearAnalysis`) before assembling.
- Verified: on a 4x4 quadrilateral mesh of order 1, raising the right half to
  order 3 takes the system from 25 to 77 equations.

Related: [[hp-adaptivity]] · [[TPZInterpolationSpace]]
