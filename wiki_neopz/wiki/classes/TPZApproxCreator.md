# TPZApproxCreator — API card

Generated from `Pre/TPZApproxCreator.h` — do not edit by hand.

Include: `"TPZApproxCreator.h"` (in C++ code: `#include "TPZApproxCreator.h"`)

Public methods (exact declarations from the header):
- `TPZApproxCreator() = default`
- `TPZApproxCreator(TPZGeoMesh * gmesh)`
- `~TPZApproxCreator() = default`
- `int InsertMaterialObject(TPZMaterial * mat)`
- `int InsertMaterialObject(TPZBndCond * mat)`
- `void SetNState(int nstate)`
- `int NState()`
- `TPZGeoMesh *GeoMesh()`
- `const TPZGeoMesh *GeoMesh() const`
- `HybridizationType HybridType() const`
- `virtual void SetHybridType(HybridizationType hybrid) = 0`
- `bool &IsRigidBodySpaces()`
- `const bool &IsRigidBodySpaces() const`
- `HybridizationData HybridData() const`
- `void SetHybridData(const HybridizationData &copy)`
- `virtual void SetProbType(ProblemType prob) = 0`
- `const ProblemType ProbType() const`
- `const int NumMeshes() const`
- `void SetDefaultOrder(const int ord)`
- `int &GetDefaultOrder()`
- `void SetExtraInternalOrder(const int ord)`
- `int &GetExtraInternalOrder()`
- `void SetShouldCondense( bool isCondensed)`
- `bool GetShouldCondense( bool isCondensed)`
- `virtual TPZMultiphysicsCompMesh *CreateApproximationSpace() = 0`
- `void Print(std::ostream &out = std::cout)`
- `void SetHybridizeBoundary()`
- `void SetMeshElementType()`
