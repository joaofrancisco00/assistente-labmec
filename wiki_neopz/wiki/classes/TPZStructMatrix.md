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
- Abstract base class — NEVER instantiate `TPZStructMatrix` directly. Use concrete subclasses: `TPZSkylineStructMatrix<STATE>` (symmetric), `TPZSkylineNSymStructMatrix<STATE>` (non-symmetric), `TPZSpStructMatrix<STATE>` (general sparse), or `TPZSSpStructMatrix<STATE>` (symmetric sparse).
