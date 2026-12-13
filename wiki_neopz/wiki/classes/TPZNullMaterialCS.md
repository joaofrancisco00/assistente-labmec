# TPZNullMaterialCS — API card

Generated from `Material/TPZNullMaterialCS.h` — do not edit by hand.

Include: `"TPZNullMaterialCS.h"` (in C++ code: `#include "TPZNullMaterialCS.h"`)

Public methods (exact declarations from the header):
- `explicit TPZNullMaterialCS(int matid) : TPZRegisterClassId(&TPZNullMaterialCS::ClassId), TBase(matid)`
- `TPZNullMaterialCS(int matid, int dimension, int nstate) : TPZRegisterClassId(&TPZNullMaterialCS::ClassId), TBase(matid)`
- `TPZNullMaterialCS() : TPZRegisterClassId(&TPZNullMaterialCS::ClassId), TBase()`
- `TPZNullMaterialCS(const TPZNullMaterialCS<TVar> &copy) : TBase(copy), fDim(copy.fDim), fNState(copy.fNState)`
- `TPZNullMaterialCS<TVar> &operator=(const TPZNullMaterialCS<TVar> &copy)`
- `[[nodiscard]] std::string Name() const override`
- `[[nodiscard]] int Dimension() const override`
- `void SetDimension(int dim)`
- `[[nodiscard]] int NStateVariables() const override`
- `void SetNStateVariables(int nstate)`
- `void FillDataRequirements(TPZVec<TPZMaterialDataT<TVar>> &datavec) const override`
- `void Solution(const TPZVec<TPZMaterialDataT<TVar>> &datavec, int var, TPZVec<TVar> &sol) override`
- `void Contribute(const TPZVec<TPZMaterialDataT<TVar>> &datavec, REAL weight, TPZFMatrix<TVar> &ek, TPZFMatrix<TVar> &ef) override`
- `void ContributeBC(const TPZVec<TPZMaterialDataT<TVar>> &datavec, REAL weight, TPZFMatrix<TVar> &ek, TPZFMatrix<TVar> &ef, TPZBndCondT<TVar> &bc) override`
- `void Print(std::ostream &out) const override`
- `[[nodiscard]] int VariableIndex(const std::string &name) const override`
- `[[nodiscard]] int NSolutionVariables(int var) const override`
- `[[nodiscard]] int ClassId() const override`
- `void Write(TPZStream &buf, int withclassid) const override`
- `void Read(TPZStream &buf, void *context) override`
- `[[nodiscard]] TPZMaterial *NewMaterial() const override`
