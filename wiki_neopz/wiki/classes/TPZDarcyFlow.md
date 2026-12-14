# TPZDarcyFlow — API card

Generated from `Material/DarcyFlow/TPZDarcyFlow.h` — do not edit by hand.

Include: `"DarcyFlow/TPZDarcyFlow.h"` (in C++ code: `#include "DarcyFlow/TPZDarcyFlow.h"`)

Public methods (exact declarations from the header):
- `TPZDarcyFlow()`
- `TPZDarcyFlow(int id, int dim)`
- `TPZDarcyFlow(const TPZDarcyFlow &copy)`
- `TPZDarcyFlow& operator=(const TPZDarcyFlow &copy)`
- `[[nodiscard]] std::string Name() const override`
- `[[nodiscard]] int Dimension() const override`
- `[[nodiscard]] int NStateVariables() const override`
- `int NEvalErrors() const override`
- `virtual void SetDimension(int dim)`
- `void Contribute(const TPZMaterialDataT<STATE> &data, STATE weight, TPZFMatrix<STATE> &ek, TPZFMatrix<STATE> &ef) override`
- `void ContributeBC(const TPZMaterialDataT<STATE> &data, STATE weight, TPZFMatrix<STATE> &ek, TPZFMatrix<STATE> &ef, TPZBndCondT<STATE> &bc) override`
- `[[nodiscard]] int VariableIndex(const std::string &name) const override`
- `[[nodiscard]] int NSolutionVariables(int var) const override`
- `void Solution(const TPZMaterialDataT<STATE> &data, int var, TPZVec<STATE> &solOut) override`
- `void GetSolDimensions(uint64_t &u_len, uint64_t &du_row, uint64_t &du_col) const override`
- `void Errors(const TPZMaterialDataT<STATE> &data, TPZVec<REAL> &errors) override`
- `virtual void ErrorNames(TPZVec<std::string> &names) const override`
- `void FillDataRequirements(TPZMaterialData &data) const override`
- `void FillBoundaryConditionDataRequirements(int type, TPZMaterialData &data) const override`
- `[[nodiscard]] int ClassId() const override`
- `[[nodiscard]] TPZMaterial *NewMaterial() const override`
- `void Print(std::ostream & out) const override`

Does NOT exist (common mistakes):
- H1 Darcy or heat conduction with coefficient k: -div(k grad u) = f. Boundary types: **0** Dirichlet u = val2[0]; **1** Neumann k du/dn = val2[0] (outward); **2** Robin k du/dn + val1(0,0) u = val2[0]. Post-processing: `"Solution"`/`"Pressure"`, `"Derivative"`, `"Flux"` (= -k grad u).
- Always call `mat->SetConstantPermeability(k);` in H1 Darcy. Inherits `SetForcingFunction` and `CreateBC` from `TPZMatBase`; exact errors are computed via `TPZLinearAnalysis::SetExact(exactSol, pOrder)` + `TPZManVector<REAL, 3> errors(3, 0.0); an.PostProcessError(errors, false);` (**always** pre-allocate `errors` with size 3 — an empty `TPZVec<REAL> errors;` triggers `DebugStop`; do NOT call `EvaluateError` directly on `TPZCompMesh`).
