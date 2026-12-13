# TPZLagrangeMultiplierCS — API card

Generated from `Material/TPZLagrangeMultiplierCS.h` — do not edit by hand.

Include: `"TPZLagrangeMultiplierCS.h"` (in C++ code: `#include "TPZLagrangeMultiplierCS.h"`)

Public methods (exact declarations from the header):
- `TPZLagrangeMultiplierCS() : TBase(),TPZRegisterClassId(&TPZLagrangeMultiplierCS::ClassId)`
- `TPZLagrangeMultiplierCS(int nummat, int dimension, int nstate=1) : TPZRegisterClassId(&TPZLagrangeMultiplierCS::ClassId), TBase(nummat), fNStateVariables(nstate), fDimension(dimension)`
- `virtual ~TPZLagrangeMultiplierCS()`
- `TPZMaterial *NewMaterial() const override`
- `int Dimension() const override`
- `virtual void SetMultiplier(const TVar mult)`
- `TVar Multiplier()`
- `void SetLinear(bool linear)`
- `bool GetLinear() const`
- `std::string Name() const override`
- `void ContributeInterface(const TPZMaterialDataT<TVar> &data, const std::map<int, TPZMaterialDataT<TVar>> &dataleft, const std::map<int, TPZMaterialDataT<TVar>> &dataright, REAL weight, TPZFMatrix<TVar> &ek, TPZFMatrix<TVar> &ef) override`
- `void FillDataRequirementsInterface(TPZMaterialDataT<TVar> &data, std::map<int, TPZMaterialDataT<TVar>> &datavec_left, std::map<int, TPZMaterialDataT<TVar>> &datavec_right) override`
- `void Contribute(const TPZVec<TPZMaterialDataT<TVar>> &datavec, REAL weight, TPZFMatrix<TVar> &ek, TPZFMatrix<TVar> &ef) override`
- `void ContributeBC(const TPZVec<TPZMaterialDataT<TVar>> &datavec, REAL weight, TPZFMatrix<TVar> &ek, TPZFMatrix<TVar> &ef, TPZBndCondT<TVar> &bc) override`
- `void Solution(const TPZVec<TPZMaterialDataT<TVar>> &datavec, int var, TPZVec<TVar> &sol) override`
- `void ContributeBCInterface(const TPZMaterialDataT<TVar> &data, const std::map<int, TPZMaterialDataT<TVar>> &dataleft, REAL weight, TPZFMatrix<TVar> &ek, TPZFMatrix<TVar> &ef, TPZBndCondT<TVar> &bc) override`
- `void SolutionInterface(const TPZMaterialDataT<TVar> &data, const std::map<int, TPZMaterialDataT<TVar>> &dataleftvec, const std::map<int, TPZMaterialDataT<TVar>> &datarightvec, int var, TPZVec<TVar> &Solout) override`
- `void SolutionInterface(const TPZMaterialDataT<TVar> &data, const std::map<int, TPZMaterialDataT<TVar>> &dataleftvec, const std::map<int, TPZMaterialDataT<TVar>> &datarightvec, int var, TPZVec<TVar> &Solout, TPZCompEl *left,TPZCompEl *right) override`
- `int NStateVariables() const override`
- `void Print(std::ostream &out) const override`
- `int ClassId() const override`
- `void Write(TPZStream &buf, int withclassid) const override`
- `void Read(TPZStream &buf, void *context) override`
