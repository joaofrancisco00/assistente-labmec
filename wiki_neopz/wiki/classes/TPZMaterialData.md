# TPZMaterialData — API card

Generated from `Material/TPZMaterialData.h` — do not edit by hand.

Include: `"TPZMaterialData.h"` (in C++ code: `#include "TPZMaterialData.h"`)

Public methods (exact declarations from the header):
- `TPZMaterialData()`
- `TPZMaterialData(const TPZMaterialData&) = default`
- `TPZMaterialData(TPZMaterialData&&) = default`
- `virtual ~TPZMaterialData() = default`
- `TPZMaterialData& operator=(const TPZMaterialData&) = default`
- `TPZMaterialData& operator=(TPZMaterialData&&) = default`
- `[[deprecated("This call is useless")]] virtual void ComputeFunctionDivergence() = 0`
- `int ClassId() const override`
- `void Write(TPZStream &buf, int withclassid) const override`
- `void Read(TPZStream &buf, void *context) override`
- `std::string ShapeFunctionType() const`
- `void SetAllRequirements(bool set)`
- `void Print(std::ostream &out) const`
- `void PrintMathematica(std::ostream &out) const`
- `virtual void SetSolSizes(const int nSol, const int uLen, const int duRow, const int duCol) = 0`
