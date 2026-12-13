# TPZSSpStructMatrix — API card

Generated from `StrMatrix/TPZSSpStructMatrix.h` — do not edit by hand.

Include: `"TPZSSpStructMatrix.h"` (in C++ code: `#include "TPZSSpStructMatrix.h"`)

Public methods (exact declarations from the header):
- `TPZMatrix<TVar> * Create() override`
- `TPZStructMatrix * Clone() override`
- `void EndCreateAssemble(TPZBaseMatrix *mat) override`
- `int ClassId() const override`
- `void Read(TPZStream& buf, void* context) override`
- `void Write(TPZStream& buf, int withclassid) const override`
