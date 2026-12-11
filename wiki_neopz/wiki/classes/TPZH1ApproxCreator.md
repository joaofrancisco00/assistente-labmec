# TPZH1ApproxCreator — API card

Generated from `Pre/TPZH1ApproxCreator.h` — do not edit by hand.

Include: `"TPZH1ApproxCreator.h"` (in C++ code: `#include "TPZH1ApproxCreator.h"`)

Public methods (exact declarations from the header):
- `TPZH1ApproxCreator() = default`
- `TPZH1ApproxCreator(TPZGeoMesh * gmesh)`
- `~TPZH1ApproxCreator() = default`
- `virtual void SetHybridType(HybridizationType hybrid) override`
- `virtual void SetProbType(ProblemType prob) override`
- `TPZMultiphysicsCompMesh *CreateApproximationSpace() override`
- `void CreateAtomicMeshes(TPZVec<TPZCompMesh *> &meshvec)`
- `TPZCompMesh *CreateClassicH1ApproximationSpace()`
- `virtual void GroupElements(TPZMultiphysicsCompMesh *mcmesh)`
- `virtual void CondenseElements(TPZMultiphysicsCompMesh *mcmesh)`
- `void GroupAndCondenseElements(TPZMultiphysicsCompMesh *mcmesh) override`

Does NOT exist (common mistakes):
- MUST call `h1Creator.SetProbType(ProblemType::EDarcy);` (for scalar H1 problems like Poisson/Darcy) or `ProblemType::EElastic` BEFORE `CreateClassicH1ApproximationSpace()` or `CreateApproximationSpace()`; omitting `SetProbType` aborts at runtime with `DebugStop("You have to set a proper problem type!")`.
- Also call `h1Creator.SetDefaultOrder(pOrder);`, `h1Creator.InsertMaterialObject(mat);`, `h1Creator.InsertMaterialObject(bc);`, and `TPZCompMesh *cmesh = h1Creator.CreateClassicH1ApproximationSpace();` for a standard single-space H1 mesh.
