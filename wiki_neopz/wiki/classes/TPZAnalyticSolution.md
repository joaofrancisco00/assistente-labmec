# TPZAnalyticSolution — API card

Generated from `Pre/TPZAnalyticSolution.h` — do not edit by hand.

Include: `"TPZAnalyticSolution.h"` (in C++ code: `#include "TPZAnalyticSolution.h"`)

Public methods (exact declarations from the header):
- `TPZAnalyticSolution() : fSignConvention(1)`
- `TPZAnalyticSolution(const TPZAnalyticSolution &cp)`
- `TPZAnalyticSolution &operator=(const TPZAnalyticSolution &copy)`
- `TPZAutoPointer<TPZFunction<STATE> > ForcingFunction() const`
- `TPZAutoPointer<TPZFunction<STATE> > Exact() const`
- `std::function<void (const TPZVec<REAL> &loc, TPZVec<STATE> &result, TPZFMatrix<STATE> &deriv)> ExactSolution() const`
- `std::function<void (const TPZVec<REAL> &loc, TPZVec<STATE> &result)> ForceFunc() const`
- `TPZAutoPointer<TPZFunction<STATE> > TensorFunction()`
- `virtual ~TPZAnalyticSolution()`
- `virtual void Force(const TPZVec<REAL> &x, TPZVec<STATE> &force) const = 0`
- `virtual void Solution(const TPZVec<REAL> &x, TPZVec<STATE> &u, TPZFMatrix<STATE> &gradu) const = 0`
- `virtual void Sigma(const TPZVec<REAL> &x, TPZFMatrix<STATE> &tensor) const = 0`
