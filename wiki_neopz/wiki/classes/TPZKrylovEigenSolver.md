# TPZKrylovEigenSolver — API card

Generated from `Solvers/EigenSolvers/TPZKrylovEigenSolver.h` — do not edit by hand.

Include: `"TPZKrylovEigenSolver.h"` (in C++ code: `#include "TPZKrylovEigenSolver.h"`)

Public methods (exact declarations from the header):
- `TPZKrylovEigenSolver<TVar> * Clone() const override`
- `void SetTarget(TVar target) override`
- `int SolveEigenProblem(TPZVec<CTVar> &w,TPZFMatrix<CTVar> &eigenVectors) override`
- `int SolveEigenProblem(TPZVec<CTVar> &w) override`
- `int SolveGeneralisedEigenProblem(TPZVec<CTVar> &w, TPZFMatrix<CTVar> &eigenVectors) override`
- `int SolveGeneralisedEigenProblem(TPZVec<CTVar> &w) override`
- `void SetSpectralTransform(TPZSpectralTransform<TVar> &s)`
- `inline TPZAutoPointer<TPZSpectralTransform<TVar>> SpectralTransform()`
- `inline void SetNEigenpairs(int n) override`
- `void ApplyOperator(const TPZFMatrix<TVar> &x, TPZFMatrix<TVar> &res) const override`
- `[[nodiscard]] int64_t SystemSize() const override`
- `[[nodiscard]] int64_t NRows() const override`

Does NOT exist (common mistakes):
- Arnoldi (Krylov) eigensolver for large sparse problems (`#include "TPZKrylovEigenSolver.h"`): it only needs products with the matrix, so sparse or skyline structural matrices are fine. `TPZKrylovEigenSolver<STATE> solver; solver.SetNEigenpairs(nev); solver.SetKrylovDim(10 * nev); solver.SetAsGeneralised(false);` then `an.SetSolver(solver);`. For eigenvalues near a target use shift-and-invert: `TPZSTShiftAndInvert<STATE> st; st.SetShift(target); solver.SetSpectralTransform(st);` (`TPZSpectralTransform.h`).
