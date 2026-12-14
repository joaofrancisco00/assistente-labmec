# TPZFNMatrix — API card

Generated from `Matrix/pzfmatrix.h` — do not edit by hand.

Include: `"pzfmatrix.h"` (in C++ code: `#include "pzfmatrix.h"`)

Public methods (exact declarations from the header):
- `inline TPZFNMatrix(int64_t row, int64_t col) : TPZRegisterClassId(&TPZFNMatrix<N,TVar>::ClassId), TPZFMatrix<TVar>(row,col,fBuf,N)`
- `inline TPZFNMatrix() : TPZRegisterClassId(&TPZFNMatrix<N,TVar>::ClassId), TPZFMatrix<TVar>(0,0,fBuf,N)`
- `inline TPZFNMatrix(const TPZFMatrix<TVar> &copy) : TPZRegisterClassId(&TPZFNMatrix<N,TVar>::ClassId), TPZFMatrix<TVar>(0,0,fBuf,N)`
- `inline TPZFNMatrix(const TPZFNMatrix<N,TVar> &copy) : TPZRegisterClassId(&TPZFNMatrix<N,TVar>::ClassId), TPZFMatrix<TVar>(0,0,fBuf,N)`
- `virtual ~TPZFNMatrix()`
- `CLONEDEF(TPZFNMatrix) inline TPZFNMatrix(int64_t row, int64_t col, const TVar &val) : TPZRegisterClassId(&TPZFNMatrix<N,TVar>::ClassId), TPZFMatrix<TVar>(row,col,fBuf,N)`
- `inline TPZFMatrix<TVar> &operator=(const TPZFMatrix<TVar> &copy)`
- `inline TPZFMatrix<TVar> &operator=(const TVar val)`
- `inline TPZFNMatrix<N, TVar> &operator=(const TPZFNMatrix<N, TVar> &copy)`
- `inline TPZFNMatrix<N,TVar>(const std::initializer_list< std::initializer_list<TVar> > &list): TPZRegisterClassId(&TPZFNMatrix<N,TVar>::ClassId), TPZFMatrix<TVar>(0,0,fBuf,N)`
- `TPZFNMatrix<N,TVar>& operator= (const std::initializer_list< std::initializer_list<TVar> >& list)`
- `int ClassId() const override`
- `void Read(TPZStream &buf, void *context) override`
- `void Write(TPZStream &buf, int withclassid) const override`

Does NOT exist (common mistakes):
- `TPZFMatrix` with N entries of stack storage (`#include "pzfmatrix.h"`). The template order is `TPZFNMatrix<N, TVar>`: the storage size comes FIRST (`TPZFNMatrix<9, STATE> K(3, 3, 0.);`, TVar defaults to REAL). It grows to the heap if needed and has the same interface as `TPZFMatrix` (`Rows()`, `Cols()`, `M(i, j)`, `Zero()`).
