# TPZMatrixSolver — API card

Generated from `Solvers/TPZMatrixSolver.h` — do not edit by hand.

Include: `"TPZMatrixSolver.h"` (in C++ code: `#include "TPZMatrixSolver.h"`)

Public methods (exact declarations from the header):
- `TPZMatrixSolver(TPZAutoPointer<TPZMatrix<TVar> > mat)`
- `TPZMatrixSolver()`
- `TPZMatrixSolver(const TPZMatrixSolver<TVar> &Source)`
- `virtual ~TPZMatrixSolver()`
- `virtual void Solve(const TPZFMatrix<TVar> &F, TPZFMatrix<TVar> &result, TPZFMatrix<TVar> *residual = 0) = 0`
- `virtual void Decompose()`
- `virtual void SetMatrix(TPZAutoPointer<TPZBaseMatrix> Refmat)`
- `virtual void UpdateFrom(TPZAutoPointer<TPZBaseMatrix> mat_base)`
- `void ResetMatrix() override`
- `virtual void SetReferenceMatrix(TPZAutoPointer<TPZBaseMatrix> matrix)`
- `TPZAutoPointer<TPZMatrix<TVar> > Matrix() const`
- `void ReallocMatrix()`
- `virtual MSolver Solver()`
- `int ClassId() const override`
- `void Write(TPZStream &buf, int withclassid) const override`
- `void Read(TPZStream &buf, void *context) override`
- `virtual TPZPardisoSolver<TVar> *GetPardisoControl()`

Does NOT exist (common mistakes):
- Base of `TPZStepSolver` (`#include "TPZMatrixSolver.h"`). After `an.SetSolver(step); an.Run();` the solver used by a `TPZLinearAnalysis` is `TPZMatrixSolver<STATE> &ms = an.MatrixSolver<STATE>();` and the assembled (and possibly factorized) matrix is `ms.Matrix()` (a `TPZAutoPointer<TPZMatrix<STATE>>`): `ms.Matrix()->Rows()` equals `cmesh->NEquations()`.
