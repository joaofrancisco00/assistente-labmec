---
type: concept
status: verified
updated: 2026-12-11
confidence: high
tags:
  - neopz
---

# Non-symmetric systems: structural matrix and direct solver

Convection-diffusion, non-symmetric Jacobians in Newton loops and other
non-self-adjoint operators produce a NON-symmetric stiffness matrix. The
storage chosen by the structural matrix must be non-symmetric too, and the
direct solver is LU (`ELU`).

| Structural matrix | Header | Storage | Notes |
|---|---|---|---|
| `TPZSkylineNSymStructMatrix<STATE>` | `"TPZSkylineNSymStructMatrix.h"` | non-symmetric skyline | always available, the default choice |
| `TPZSpStructMatrix<STATE>` | `"TPZSpStructMatrix.h"` | general sparse (CSR) | a direct LU solve needs MKL/Pardiso |
| `TPZFStructMatrix<STATE>` | `"pzfstrmatrix.h"` | dense | small problems only |
| `TPZBandStructMatrix<STATE>` | `"pzbstrmatrix.h"` | banded | small bandwidth meshes |

`TPZSkylineStructMatrix` and `TPZSSpStructMatrix` store only HALF the matrix
(symmetric): with a non-symmetric operator they silently give a wrong system.
`ECholesky` and `ELDLt` also assume symmetry.

```cpp
#include "TPZLinearAnalysis.h"
#include "TPZSkylineNSymStructMatrix.h"
#include "pzstepsolver.h"

TPZLinearAnalysis an(cmesh);
TPZSkylineNSymStructMatrix<STATE> strmat(cmesh);
strmat.SetNumThreads(4);
an.SetStructuralMatrix(strmat);        // by reference, never &strmat
TPZStepSolver<STATE> solver;
solver.SetDirect(ELU);
an.SetSolver(solver);
an.Assemble();
an.Solve();
```

- Pass the structural matrix by reference. The pointer overload of
  `SetStructuralMatrix` takes ownership through `TPZAutoPointer`; giving it the
  address of a stack object frees it twice.
- In a hand-written Newton loop, reset the factorisation flag after each
  `Assemble()`: `an.MatrixSolver<STATE>().Matrix()->SetIsDecomposed(ENoDecompose);`.
- Iterative alternative: GMRES (`solver.SetGMRES(...)`), since CG needs a symmetric
  positive definite matrix.

Related: [[TPZStructMatrix]] · [[TPZStepSolver]]
