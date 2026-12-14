# TPZMatPoisson — API card

Generated from `Material/Poisson/TPZMatPoisson.h` — do not edit by hand.

Include: `"Poisson/TPZMatPoisson.h"` (in C++ code: `#include "Poisson/TPZMatPoisson.h"`)

Public methods (exact declarations from the header):
- `TPZMatPoisson() = default`
- `TPZMatPoisson(int id, int dim)`
- `std::string Name() const override`
- `void SetScaleFactor(REAL scale)`
- `[[nodiscard]] REAL ScaleFactor() const`
- `int Dimension() const override`
- `int NStateVariables() const override`
- `int NEvalErrors() const override`
- `virtual void SetDimension(int dim)`
- `void Contribute(const TPZMaterialDataT<TVar> &data, REAL weight, TPZFMatrix<TVar> &ek, TPZFMatrix<TVar> &ef) override`
- `void ContributeBC(const TPZMaterialDataT<TVar> &data, REAL weight, TPZFMatrix<TVar> &ek, TPZFMatrix<TVar> &ef, TPZBndCondT<TVar> &bc) override`
- `TPZMaterial * NewMaterial() const override`
- `int VariableIndex(const std::string &name)const override`
- `int NSolutionVariables(int var) const override`
- `void Solution(const TPZMaterialDataT<TVar> &data, int var, TPZVec<TVar> &solOut) override`
- `void GetSolDimensions(uint64_t &u_len, uint64_t &du_row, uint64_t &du_col) const override`
- `void Errors(const TPZMaterialDataT<TVar>&data, TPZVec<REAL> &errors) override`
- `virtual int ClassId() const override`

Does NOT exist (common mistakes):
- Solves -div(grad u) = f with coefficient 1. `SetParameters`, `SetConductivity`, `SetK`, `SetPermeability`, `SetDiffusion` do NOT exist. For a constant conductivity k (heat) or permeability (Darcy) divide the source and the Neumann fluxes by k: -k lap(u) = f is -lap(u) = f/k. `SetScaleFactor` is not a conductivity: it multiplies both the matrix and the right-hand side.
- Boundary condition types of `mat->CreateBC(mat, bcId, type, val1, val2)` in `TPZMatPoisson` (from `ContributeBC`): **0 = Dirichlet** u = val2[0], imposed by penalty (`TPZMaterial::fBigNumber`); val1 is not used. **1 = Neumann**: prescribed normal flux k du/dn = val2[0] added to the load vector; val1 is not used. **2**: penalty-based and incomplete in `TPZMatPoisson` (it multiplies `fBigNumber` by val1 and falls through to a 'not implemented' message), so it is NOT a usable Robin condition: for a Robin/mixed condition derive your own material and override `ContributeBC`. val1 is a `TPZFMatrix<STATE>(1, 1, 0.)` and val2 a `TPZManVector<STATE, 1>` (a `TPZFMatrix` val2 does not compile).
- Dirichlet penalty: the value is `TPZMaterial::fBigNumber` (a per-material member, default 1e11 for double). Change it with the public setter on the DOMAIN material before building the mesh: `mat->SetBigNumber(1e8);` (`BigNumber()` reads it). No derived class is needed.
- Integration order: `SetForcingFunction(f, pOrder)` — the 2nd argument is the polynomial order of the source used to raise the quadrature: the element integrates with roughly p_element + pOrder (`IntegrationRuleOrder`). For a non-polynomial source (sin, exp) pass a higher value, e.g. `mat->SetForcingFunction(f, 6);`. Same for `bc->SetForcingFunctionBC(g, pOrder)` and `mat->SetExactSol(u, pOrder)`. Raising the element order p also raises it, but costs extra unknowns.
- VTK / `Solution` variable names: `"Solution"` (scalar u) and `"Derivative"` (gradient vector) — e.g. `TPZVec<std::string> fields = {"Solution", "Derivative"};`. `"Sol"`, `"State"`, `"Flux"`, `"Pressure"` do NOT exist for `TPZMatPoisson`.
- `TPZMatPoisson` solves only -div(grad u) = f (diffusion scaled by `SetScaleFactor`), with no convection or reaction term and no diffusion coefficient setter: for convection-diffusion derive your own material from `TPZMatPoisson<STATE>` and override `Contribute` using the real shape data (`data.phi`, `data.dphix` converted with `TPZAxesTools<REAL>::Axes2XYZ`), never placeholder zeros.
- Inherits `SetForcingFunction`, `CreateBC` from `TPZMaterialT`/`TPZMatBase` and `SetExactSol` from `TPZMatErrorSingleSpace<STATE>`; exact errors are computed via `TPZLinearAnalysis::SetExact(...)` + `TPZManVector<REAL, 3> errors(3, 0.0); an.PostProcessError(errors, false);` (always pre-allocate `errors` with size 3).
