# TPZLapackEigenSolver — API card

Generated from `Solvers/EigenSolvers/TPZLapackEigenSolver.h` — do not edit by hand.

Include: `"TPZLapackEigenSolver.h"` (in C++ code: `#include "TPZLapackEigenSolver.h"`)

Public methods (exact declarations from the header):
- `TPZLapackEigenSolver()`
- `TPZLapackEigenSolver(const TPZLapackEigenSolver &copy) = default`
- `TPZLapackEigenSolver(TPZLapackEigenSolver &&rval) = default`
- `TPZLapackEigenSolver& operator=(const TPZLapackEigenSolver &copy) = default`
- `TPZLapackEigenSolver& operator=(TPZLapackEigenSolver &&rval) = default`
- `~TPZLapackEigenSolver() = default`
- `int SolveEigenProblem(TPZVec<CTVar> &w,TPZFMatrix<CTVar> &eigenVectors) override`
- `int SolveEigenProblem(TPZVec<CTVar> &w) override`
- `int SolveGeneralisedEigenProblem(TPZVec<CTVar> &w,TPZFMatrix<CTVar> &eigenVectors) override`
- `int SolveGeneralisedEigenProblem(TPZVec<CTVar> &w) override`
- `virtual void SetNEigenpairs(int n) override`
- `int ClassId() const override`
- `TPZLapackEigenSolver<TVar>* Clone() const override`
- `[[nodiscard]] int SolveHessenbergEigenProblem(TPZFMatrix<TVar> &A, TPZVec<CTVar> &w,TPZFMatrix<CTVar> &eigenVectors)`
- `[[nodiscard]] int SolveHessenbergEigenProblem(TPZFMatrix<TVar> &A, TPZVec<CTVar> &w)`

Does NOT exist (common mistakes):
- Unrelated to the Eigen3 library: needs LAPACK (`#ifdef PZ_USING_LAPACK`).
- Accepts ONLY a dense `TPZFMatrix` (`TPZFStructMatrix<STATE>`, `#include "pzfstrmatrix.h"`) or a symmetric band `TPZSBMatrix`. With `TPZSkylineStructMatrix`, `TPZSpStructMatrix` or `TPZSSpStructMatrix` it aborts at run time with `ERROR:Unsupported type` (`DebugStop`). For a large sparse problem use `TPZKrylovEigenSolver<STATE>`.
- `SolveEigenProblem(A, w)` / `SolveGeneralisedEigenProblem(A, B, w)` are protected. Public flow: `eig.SetMatrixA(new TPZFMatrix<STATE>(K)); eig.SetMatrixB(new TPZFMatrix<STATE>(M)); eig.SetAsGeneralised(true); TPZVec<CSTATE> w; eig.Solve(w);` (eigenvalues are complex: `CSTATE`).
