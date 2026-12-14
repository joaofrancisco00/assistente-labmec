# TPZEigenAnalysis — API card

Generated from `Analysis/TPZEigenAnalysis.h` — do not edit by hand.

Include: `"TPZEigenAnalysis.h"` (in C++ code: `#include "TPZEigenAnalysis.h"`)

Public methods (exact declarations from the header):
- `TPZEigenAnalysis()`
- `TPZEigenAnalysis(TPZCompMesh *mesh, const RenumType& renumtype = RenumType::EDefault, std::ostream &out = std::cout)`
- `TPZEigenAnalysis(TPZAutoPointer<TPZCompMesh> mesh, const RenumType& renumtype = RenumType::EDefault, std::ostream &out = std::cout)`
- `template<class TVar> TPZLinearEigenSolver<TVar> &EigenSolver()`
- `void SetSolver(const TPZSolver &solver) override`
- `void Assemble() override`
- `void AssembleMat(const TPZEigenAnalysis::Mat mat)`
- `int ClassId() const override`

Does NOT exist (common mistakes):
- Unrelated to the Eigen3 library: it solves eigen*value* problems and needs LAPACK (`PZ_USING_LAPACK`), not `USING_EIGEN`. Never guard it with `#ifdef PZ_USING_EIGEN`.
- Results after `an.Assemble(); an.Solve();`: `TPZVec<CSTATE> &w = an.GetEigenvalues();` and `TPZFMatrix<CSTATE> &v = an.GetEigenvectors();` (from `TPZEigenAnalysisBase`; `Eigenvalues()`/`Eigenvectors()` without `Get` do NOT exist).
- `EigenSolver()` is a template: `an.EigenSolver<STATE>()` — `an.EigenSolver()` without `<STATE>` does not compile. Eigenvalues are complex: `TPZVec<CSTATE> w`, never `TPZVec<STATE>`.
- A generalised problem K x = lambda M x in `TPZEigenAnalysis` needs a material implementing `TPZMatGeneralisedEigenVal`; `TPZMatPoisson` is not one. For a small problem assemble K and M with `TPZFStructMatrix` and use `TPZLapackEigenSolver` directly (see the metis-lapack-eigen recipe).
