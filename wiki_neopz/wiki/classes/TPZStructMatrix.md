# TPZStructMatrix — API card

Generated from `StrMatrix/TPZStructMatrix.h` — do not edit by hand.

Include: `"TPZStructMatrix.h"` (in C++ code: `#include "TPZStructMatrix.h"`)

Public methods (exact declarations from the header):
- `TPZStructMatrix() = default`
- `~TPZStructMatrix()`
- `TPZStructMatrix(const TPZStructMatrix &)`
- `TPZStructMatrix(TPZStructMatrix &&) = delete`
- `TPZStructMatrix& operator=(const TPZStructMatrix &) = default`
- `TPZStructMatrix& operator=(TPZStructMatrix &&) = delete`
- `TPZStructMatrix(TPZCompMesh *)`
- `TPZStructMatrix(TPZAutoPointer<TPZCompMesh>)`
- `virtual TPZStructMatrix *Clone() = 0`
- `virtual TPZBaseMatrix * Create() = 0`
- `void SetMesh(TPZCompMesh *)`
- `void SetMesh(TPZAutoPointer<TPZCompMesh>)`
- `inline TPZCompMesh *Mesh() const`
- `void SetMaterialIds(const std::set<int> &materialids)`
- `inline const std::set<int> &MaterialIds()`
- `inline bool ShouldCompute(int matid) const`
- `inline void FilterEquations(TPZVec<int64_t> &origindex, TPZVec<int64_t> &destindex) const`
- `inline void SetEquationRange(int64_t mineq, int64_t maxeq)`
- `inline bool HasRange() const`
- `inline TPZEquationFilter &EquationFilter()`
- `inline int64_t NReducedEquations() const`
- `void SetApplyConstraintInternal(bool flag)`
- `bool ApplyConstraintInternal()`
- `int ComputeElementColors(TPZVec<int> &elementcolors)`
- `int ClassId() const override`
- `void Read(TPZStream& buf, void* context) override`
- `void Write(TPZStream& buf, int withclassid) const override`

Does NOT exist (common mistakes):
- Non-symmetric systems (convection, non-symmetric Newton Jacobian): `TPZSkylineNSymStructMatrix<STATE> strmat(cmesh);` (`#include "TPZSkylineNSymStructMatrix.h"`, always available) with `solver.SetDirect(ELU)`; or `TPZSpStructMatrix<STATE>` (`#include "TPZSpStructMatrix.h"`, sparse; a direct LU solve needs MKL/Pardiso); `TPZFStructMatrix<STATE>` (dense, small problems) and `TPZBandStructMatrix<STATE>` (`pzbstrmatrix.h`, banded) also take ELU. `TPZSkylineStructMatrix` and `TPZSSpStructMatrix` are SYMMETRIC storage: never pair them with a non-symmetric operator. ECholesky/ELDLt assume symmetry.
- Pass the structural matrix by reference: `an.SetStructuralMatrix(strmat);` — NEVER `an.SetStructuralMatrix(&strmat)` with a stack object (the pointer overload takes ownership through `TPZAutoPointer` and frees it twice).
- Abstract base class — NEVER instantiate `TPZStructMatrix` directly. Use concrete subclasses: `TPZSkylineStructMatrix<STATE>` (symmetric), `TPZSkylineNSymStructMatrix<STATE>` (non-symmetric), `TPZSpStructMatrix<STATE>` (general sparse), or `TPZSSpStructMatrix<STATE>` (symmetric sparse).
