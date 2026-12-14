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

Does NOT exist (common mistakes):
- Symmetric sparse structural matrix (`#include "TPZSSpStructMatrix.h"`): its matrix is solved by MKL Pardiso, so it only runs when NeoPZ was built with MKL. For code that runs with or without MKL, guard both the include and the declaration and fall back to skyline: `#ifdef PZ_USING_MKL` / `#include "TPZSSpStructMatrix.h"` / `#else` / `#include "pzskylstrmatrix.h"` / `#endif`, then `#ifdef PZ_USING_MKL TPZSSpStructMatrix<STATE> strmat(cmesh); #else TPZSkylineStructMatrix<STATE> strmat(cmesh); #endif an.SetStructuralMatrix(strmat);` with `solver.SetDirect(ECholesky)` (or `ELDLt`) in both branches.
