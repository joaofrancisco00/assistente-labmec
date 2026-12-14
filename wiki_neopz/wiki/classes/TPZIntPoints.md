# TPZIntPoints — API card

Generated from `Integral/tpzintpoints.h` — do not edit by hand.

Include: `"tpzintpoints.h"` (in C++ code: `#include "tpzintpoints.h"`)

Public methods (exact declarations from the header):
- `virtual ~TPZIntPoints()`
- `TPZIntPoints()`
- `TPZIntPoints(const TPZIntPoints &copy)`
- `TPZIntPoints &operator=(const TPZIntPoints &copy)`
- `virtual void Name(std::string &name) const`
- `virtual int NPoints() const = 0`
- `virtual void Point(int i, TPZVec<REAL> &pos, REAL &w) const = 0`
- `virtual void SetOrder(TPZVec<int> &ord,int type = 0) = 0`
- `virtual void GetOrder(TPZVec<int> &ord) const = 0`
- `virtual int GetMaxOrder() const`
- `virtual int Dimension() const = 0`
- `virtual TPZIntPoints *Clone() const = 0`
- `virtual TPZIntPoints *PrismExtend(int order) = 0`
- `virtual void SetType(int type,int order)`
- `virtual void Print(std::ostream &out) const`

Does NOT exist (common mistakes):
- Integration rule of a computational element (`#include "tpzintpoints.h"`): `const TPZIntPoints &rule = cel->GetIntegrationRule(); TPZManVector<REAL,3> qsi(dim); REAL w; for (int ip = 0; ip < rule.NPoints(); ip++) { rule.Point(ip, qsi, w); ... }`. Points and weights are in the MASTER element (a quadrilateral's weights sum to 4, the area of [-1,1]^2): for a physical integral multiply `w` by the Jacobian determinant from `gel->Jacobian(qsi, jac, axes, detjac, jacinv)`.
