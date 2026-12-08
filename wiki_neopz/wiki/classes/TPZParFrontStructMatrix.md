# TPZParFrontStructMatrix — API card

Generated from `StrMatrix/TPZParFrontStructMatrix.h` — do not edit by hand.

Include: `"TPZParFrontStructMatrix.h"` (in C++ code: `#include "TPZParFrontStructMatrix.h"`)

Public methods (exact declarations from the header):
- `TPZStructMatrix *Clone() override`
- `TPZParFrontStructMatrix( TPZCompMesh *mesh )`
- `int ClassId() const override`
- `virtual ~TPZParFrontStructMatrix()`
- `virtual TPZMatrix<TVar> * CreateAssemble( TPZFMatrix<TVar> &rhs)`
- `virtual void Assemble(TPZMatrix<TVar> & mat, TPZFMatrix<TVar> & rhs)`
- `static void *ElementAssemble(void *t)`
- `static void *GlobalAssemble(void *t)`

Does NOT exist (common mistakes):
- `TPZParFrontStructMatrix<TFront, TVar = STATE, TPar = TPZStructMatrixOR<TVar>>` is a template class whose first template parameter `TFront` has NO default (`TPZParFrontStructMatrix strmat(cmesh);` fails to compile). Always specify the front matrix type explicitly, e.g. `#include "TPZParFrontStructMatrix.h"` + `#include "TPZFrontSym.h"` and `TPZParFrontStructMatrix<TPZFrontSym<STATE>> strmat(cmesh); strmat.SetNumThreads(4);` (or `TPZFrontNonSym<STATE>` from `"TPZFrontNonSym.h"` for non-symmetric systems).
