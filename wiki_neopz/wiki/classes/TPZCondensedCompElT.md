# TPZCondensedCompElT — API card

Generated from `Mesh/pzcondensedcompel.h` — do not edit by hand.

Include: `"pzcondensedcompel.h"` (in C++ code: `#include "pzcondensedcompel.h"`)

Public methods (exact declarations from the header):
- `TPZCondensedCompElT(TPZCompEl *ref, bool keepmatrix = true)`
- `TPZCondensedCompElT(const TPZCondensedCompElT<TVar> &copy, TPZCompMesh &mesh)`
- `TPZMatRed<TVar, TPZFMatrix<TVar> > &Matrix()`
- `class TPZCompEl *Clone(TPZCompMesh &mesh) const override`
- `virtual TPZCompEl *ClonePatchEl(TPZCompMesh &mesh, std::map<int64_t,int64_t> & gl2lcConMap, std::map<int64_t,int64_t> & gl2lcElMap) const override`
- `virtual void LoadSolution() override`
- `void CalcStiff(TPZElementMatrixT<TVar> &ek,TPZElementMatrixT<TVar> &ef) override`
- `void CalcResidual(TPZElementMatrixT<TVar> &ef) override`
- `void PermuteActiveConnects(TPZManVector<int64_t> &perm) override`
- `virtual int ClassId() const override`
