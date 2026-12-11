# TPZHCurlProjection — API card

Generated from `Material/Projection/TPZHCurlProjection.h` — do not edit by hand.

Include: `"Projection/TPZHCurlProjection.h"` (in C++ code: `#include "Projection/TPZHCurlProjection.h"`)

Public methods (exact declarations from the header):
- `TPZHCurlProjection()`
- `TPZHCurlProjection(int id, int dim)`
- `std::string Name() const override`
- `void SetScaleFactor(REAL scale)`
- `[[nodiscard]] REAL ScaleFactor() const`
- `inline int Dimension() const override`
- `inline void SetDimension(int dim)`
- `int NStateVariables() const override`
- `void Contribute(const TPZMaterialDataT<TVar> &data, REAL weight, TPZFMatrix<TVar> &ek, TPZFMatrix<TVar> &ef) override`
- `void ContributeBC(const TPZMaterialDataT<TVar> &data, REAL weight, TPZFMatrix<TVar> &ek, TPZFMatrix<TVar> &ef, TPZBndCondT<TVar> &bc) override`
- `TPZMaterial * NewMaterial() const override`
- `int VariableIndex(const std::string &name) const override`
- `int NSolutionVariables(int var) const override`
- `void Solution(const TPZMaterialDataT<TVar> &data, int var, TPZVec<TVar> &solOut) override`
- `void GetSolDimensions(uint64_t &u_len, uint64_t &du_row, uint64_t &du_col) const override`
- `void Errors(const TPZMaterialDataT<TVar> &data, TPZVec<REAL> &errors) override`
- `[[nodiscard]] int IntegrationRuleOrder(const int elPMaxOrder) const override`
- `virtual int ClassId() const override`

Does NOT exist (common mistakes):
- The target function passed to `SetForcingFunction([](const TPZVec<REAL> &x, TPZVec<STATE> &res) { ... }, pOrder)` receives `res` sized to `fDim + fCurlDim` (**3 entries in 2D**: `res[0], res[1]` = 2D vector field and `res[2]` = scalar z-curl; **6 entries in 3D**: `res[0..2]` = field and `res[3..5]` = 3D curl). Do NOT access beyond `res.size()-1`, and always call `SetAllCreateFunctionsHCurl()` + `AutoBuild()`.
