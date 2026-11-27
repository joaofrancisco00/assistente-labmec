# TPZEquationFilter — API card

Generated from `StrMatrix/TPZEquationFilter.h` — do not edit by hand.

Include: `"TPZEquationFilter.h"` (in C++ code: `#include "TPZEquationFilter.h"`)

Public methods (exact declarations from the header):
- `TPZEquationFilter()`
- `TPZEquationFilter(int64_t numeq) : fNumEq(numeq), fIsActive(false), fActiveEqs(), fExcludedEqs(), fDestIndices()`
- `TPZEquationFilter(const TPZEquationFilter&cp):fNumEq(cp.fNumEq),fIsActive(cp.fIsActive), fActiveEqs(cp.fActiveEqs),fExcludedEqs(cp.fExcludedEqs),fDestIndices(cp.fDestIndices)`
- `~TPZEquationFilter()`
- `TPZEquationFilter & operator=(const TPZEquationFilter&cp)`
- `int ClassId() const override`
- `void Read(TPZStream& buf, void* context) override`
- `void Write(TPZStream &buf, int withclassid) const override`
- `void SetMinMaxEq(int64_t mineq, int64_t maxeq)`
- `void ExcludeEquations(std::set<int64_t> &filteredeq)`
- `void SetActiveEquations(TPZVec<int64_t> &active)`
- `void BuildActEqsAndDestIndDataStructure(std::set<int64_t>& activeset)`
- `void Reset()`
- `void Filter(TPZVec<int64_t> &orig, TPZVec<int64_t> &dest) const`
- `void Filter(TPZVec<int64_t> &dest) const`
- `int64_t NActiveEquations() const`
- `int64_t NExcludedEquations() const`
- `int64_t NEqExpand() const`
- `bool IsActive() const`
- `void Scatter(const TPZBaseMatrix &vsmall, TPZBaseMatrix &vexpand) const`
- `void Gather(const TPZBaseMatrix &large, TPZBaseMatrix &gathered) const`
- `int64_t NumActive(int64_t minindex, int64_t maxindex) const`
- `void FilterSkyline(TPZVec<int64_t> &skyline) const`
- `void SetNumEq(const int64_t numEq)`
- `const TPZVec<int64_t>& GetActiveEquations() const`
- `TPZVec<int64_t>& GetActiveEquations()`
- `const TPZVec<int64_t>& GetExcludedEquations() const`
- `TPZVec<int64_t>& GetExcludedEquations()`
- `const TPZVec<int64_t>& GetDestIndices() const`
- `TPZVec<int64_t>& GetDestIndices()`

Does NOT exist (common mistakes):
- `TPZStructMatrix` is an **abstract** base class — NEVER declare `TPZStructMatrix strmat(cmesh);`. Instantiate a concrete matrix such as `TPZSkylineStructMatrix<STATE> strmat(cmesh);` or `TPZSpStructMatrix<STATE> strmat(cmesh);` and configure `TPZEquationFilter filter(cmesh->NEquations()); filter.SetActiveEquations(activeEqs); strmat.EquationFilter() = filter;`.
