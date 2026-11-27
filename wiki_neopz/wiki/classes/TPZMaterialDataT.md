# TPZMaterialDataT — API card

Generated from `Material/TPZMaterialDataT.h` — do not edit by hand.

Include: `"TPZMaterialDataT.h"` (in C++ code: `#include "TPZMaterialDataT.h"`)

Public methods (exact declarations from the header):
- `TPZMaterialDataT()`
- `[[deprecated("This call is useless")]] void ComputeFunctionDivergence() override`
- `void SetSolSizes(const int nSol, const int uLen, const int duRow, const int duCol) override`

Does NOT exist (common mistakes):
- Inherits all geometry/shape public members from `TPZMaterialData`: `phi` (N×1 shape functions), `dphix` (dim×N derivatives in element axes — note the name is `dphix`, NOT `dphi`! Convert to global XYZ with `TPZAxesTools<REAL>::Axes2XYZ(data.dphix, dphix_xyz, data.axes)`), `divphi`, `curlphi`, `axes`, `jacobian`, `jacinv`, `detjac`, `x`, `normal`, `HSize`.
- Solution members on `TPZMaterialDataT<TVar>`: `sol` (`sol[0][0]` for 1st scalar solution), `dsol` (`dsol[0](d, 0)` for derivative d of 1st solution), `divsol`, `curlsol`.
