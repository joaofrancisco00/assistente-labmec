# TPZNullMaterial — API card

Generated from `Material/TPZNullMaterial.h` — do not edit by hand.

Include: `"TPZNullMaterial.h"` (in C++ code: `#include "TPZNullMaterial.h"`)

Public methods (exact declarations from the header):
- `explicit TPZNullMaterial(int matid) : TPZRegisterClassId(&TPZNullMaterial::ClassId), TBase(matid)`
- `TPZNullMaterial(int matid, int dimension, int nstate = 1) : TPZRegisterClassId(&TPZNullMaterial::ClassId), TBase(matid)`
- `TPZNullMaterial() : TBase(), fDim(1), fNState(1)`
- `TPZNullMaterial(const TPZNullMaterial<TVar> &copy) : TBase(copy), fDim(copy.fDim), fNState(copy.fNState)`
- `TPZNullMaterial<TVar> &operator=(TPZNullMaterial &copy)`
- `[[nodiscard]] std::string Name() const override`
- `[[nodiscard]] int Dimension() const override`
- `void SetDimension(int dim)`
- `[[nodiscard]] int NStateVariables() const override`
- `void SetNStateVariables(int nstate)`
- `void FillDataRequirements(TPZMaterialData &) const override`
- `void GetSolDimensions(uint64_t &u_len, uint64_t &du_row, uint64_t &du_col) const override`
- `void Solution(const TPZMaterialDataT<TVar> &data, int var, TPZVec<TVar> &sol) override`
- `void Contribute(const TPZMaterialDataT<TVar> &data, REAL weight, TPZFMatrix<TVar> &ek, TPZFMatrix<TVar> &ef) override`
- `void ContributeBC(const TPZMaterialDataT<TVar> &data, REAL weight, TPZFMatrix<TVar> &ek, TPZFMatrix<TVar> &ef, TPZBndCondT<TVar> &bc) override`
- `void Print(std::ostream &out = std::cout) const override`
- `int VariableIndex(const std::string &name) const override`
- `[[nodiscard]] int NSolutionVariables(int var) const override`
- `[[nodiscard]] int ClassId() const override`
- `void Write(TPZStream &buf, int withclassid) const override`
- `void Read(TPZStream &buf, void *context) override`
- `[[nodiscard]] TPZMaterial *NewMaterial() const override`
