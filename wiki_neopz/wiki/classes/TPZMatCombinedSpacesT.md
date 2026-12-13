# TPZMatCombinedSpacesT — API card

Generated from `Material/TPZMatCombinedSpaces.h` — do not edit by hand.

Include: `"TPZMatCombinedSpaces.h"` (in C++ code: `#include "TPZMatCombinedSpaces.h"`)

Public methods (exact declarations from the header):
- `TPZMatCombinedSpacesT() = default`
- `virtual void FillDataRequirements(TPZVec<TPZMaterialDataT<TVar>> &datavec) const`
- `virtual void FillDataRequirements(std::map<int, TPZMaterialDataT<TVar>> &datavec) const`
- `virtual void FillBoundaryConditionDataRequirements(int type,TPZVec<TPZMaterialDataT<TVar> > &datavec) const`
- `virtual void Contribute(const TPZVec<TPZMaterialDataT<TVar>> &datavec, REAL weight,TPZFMatrix<TVar> &ek, TPZFMatrix<TVar> &ef) = 0`
- `virtual void Contribute(const TPZVec<TPZMaterialDataT<TVar>> &datavec, REAL weight,TPZFMatrix<TVar> &ef)`
- `virtual void ContributeBC(const TPZVec<TPZMaterialDataT<TVar>> &datavec, REAL weight, TPZFMatrix<TVar> &ek, TPZFMatrix<TVar> &ef, TPZBndCondT<TVar> &bc) = 0`
- `virtual void ContributeBC(const TPZVec<TPZMaterialDataT<TVar>> &datavec, REAL weight, TPZFMatrix<TVar> &ef, TPZBndCondT<TVar> &bc)`
- `virtual void Solution(const TPZVec<TPZMaterialDataT<TVar>> &datavec, int var, TPZVec<TVar> &sol) = 0`
- `[[nodiscard]] int IntegrationRuleOrder(const TPZVec<int> &elPMaxOrder) const override`
- `[[nodiscard]] int ClassId() const override`
