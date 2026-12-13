# TPZMatBase — API card

Generated from `Material/TPZMatBase.h` — do not edit by hand.

Include: `"TPZMatBase.h"` (in C++ code: `#include "TPZMatBase.h"`)

Public methods (exact declarations from the header):
- `explicit TPZMatBase() : TPZMaterialT<TVar>(),Interfaces()...`
- `explicit TPZMatBase(int id) : TPZMaterialT<TVar>(id),Interfaces()...`
- `TPZMatBase(const TPZMatBase &copy) : TPZMaterialT<TVar>(copy), Interfaces(copy)...`
- `TPZMatBase &operator=(const TPZMatBase &copy)`
- `TPZBndCondT<TVar>* CreateBC(TPZMaterial *reference, int id, int type, const TPZFMatrix<TVar> &val1, const TPZVec<TVar> &val2) override`
- `template<class... AddInterfaces> static TPZBndCondT<TVar> *CreateBCImpl(TPZMaterial *reference, int id, int type, const TPZFMatrix<TVar> &val1, const TPZVec<TVar> &val2)`
- `[[nodiscard]] int ClassId() const override`
- `void Read(TPZStream& buf, void* context) override`
- `void Write(TPZStream& buf, int withclassid) const override`
- `[[nodiscard]] int Dimension() const override = 0`
- `[[nodiscard]] int NStateVariables() const override= 0`
- `[[nodiscard]] std::string Name() const override`
- `[[nodiscard]] int NSolutionVariables(int var) const override`
- `[[nodiscard]] int VariableIndex(const std::string &name) const override`
