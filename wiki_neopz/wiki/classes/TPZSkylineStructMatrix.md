# TPZSkylineStructMatrix — API card

Generated from `StrMatrix/pzskylstrmatrix.h` — do not edit by hand.

Include: `"pzskylstrmatrix.h"` (in C++ code: `#include "pzskylstrmatrix.h"`)

Public methods (exact declarations from the header):
- `TPZMatrix<TVar> * Create() override`
- `TPZStructMatrix * Clone() override`
- `int ClassId() const override`
- `void Read(TPZStream& buf, void* context) override`
- `void Write(TPZStream& buf, int withclassid) const override`

Does NOT exist (common mistakes):
- Parallel assembly: threads are set on the structural matrix, then the matrix goes to the analysis: `TPZLinearAnalysis an(cmesh); TPZSkylineStructMatrix<STATE> strmat(cmesh); strmat.SetNumThreads(4); an.SetStructuralMatrix(strmat); an.Assemble();`. The threading scheme is the 2nd template argument: `TPZStructMatrixOR<STATE>` (default, elements pulled from a queue) or `TPZStructMatrixOT<STATE>` (graph colouring, `#include "pzstrmatrixot.h"`): `TPZSkylineStructMatrix<STATE, TPZStructMatrixOT<STATE>> strmat(cmesh);`. `TPZStructMatrixOR`/`TPZStructMatrixOT` alone are not structural matrices and cannot be passed to `SetStructuralMatrix`; `TPZLinearAnalysis` has no `SetNumThreads`. Post-processing threads: `an.SetThreadsForError(n)`, `vtk.SetNThreads(n)`.
