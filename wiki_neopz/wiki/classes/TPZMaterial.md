# TPZMaterial — API card

Generated from `Material/TPZMaterial.h` — do not edit by hand.

Include: `"TPZMaterial.h"` (in C++ code: `#include "TPZMaterial.h"`)

Public methods (exact declarations from the header):
- `TPZMaterial() = default`
- `explicit TPZMaterial(int id) : fId(id)`
- `TPZMaterial(const TPZMaterial&) = default`
- `TPZMaterial(TPZMaterial&&) = default`
- `virtual ~TPZMaterial() = default`
- `TPZMaterial& operator=(const TPZMaterial&) = default`
- `TPZMaterial& operator=(TPZMaterial&&) = default`
- `[[nodiscard]] virtual std::string Name() const`
- `[[nodiscard]] virtual int Dimension() const = 0`
- `[[nodiscard]] virtual int Id() const`
- `void SetId(int id)`
- `[[nodiscard]] virtual bool HasForcingFunction() const = 0`
- `virtual void Print(std::ostream &out = std::cout) const`
- `virtual TPZMaterial * NewMaterial() const`
- `void SetBigNumber(REAL bignumber)`
- `REAL BigNumber()`
- `[[nodiscard]] virtual int NStateVariables() const = 0`
- `[[nodiscard]] virtual int VariableIndex(const std::string &name) const`
- `[[nodiscard]] virtual int NSolutionVariables(int var) const`
- `virtual void Clone(std::map<int, TPZMaterial * > &matvec)`
- `[[nodiscard]] int ClassId() const override`
- `void Read(TPZStream& buf, void* context) override`
- `void Write(TPZStream& buf, int withclassid) const override`

Does NOT exist (common mistakes):
- Base of every material (`#include "TPZMaterial.h"`). From a mesh: `TPZMaterial *mat = cmesh->FindMaterial(id);` then `mat->Id()`, `mat->Dimension()`, `mat->NStateVariables()`, `mat->Print(std::cout)`. Boundary conditions are also materials: `cmesh->FindMaterial(bcId)` returns the `TPZBndCondT` object.
