# TPZBuildMultiphysicsMesh — API card

Generated from `Pre/pzbuildmultiphysicsmesh.h` — do not edit by hand.

Include: `"pzbuildmultiphysicsmesh.h"` (in C++ code: `#include "pzbuildmultiphysicsmesh.h"`)

Public methods (exact declarations from the header):
- `TPZBuildMultiphysicsMesh()`
- `~TPZBuildMultiphysicsMesh()`
- `static void AddElements(const TPZVec<TPZCompMesh *> &cmeshVec, TPZCompMesh *MFMesh)`
- `static void AddConnects(const TPZVec<TPZCompMesh *> &cmeshVec, TPZCompMesh *MFMesh)`
- `static void AppendConnects(TPZCompMesh *cmesh, TPZCompMesh *MFMesh)`
- `static void TransferFromMeshes(const TPZVec<TPZCompMesh *> &cmeshVec, TPZCompMesh *MFMesh)`
- `static void TransferFromMeshes(const TPZVec<TPZAutoPointer<TPZCompMesh> > &cmeshVec, TPZAutoPointer<TPZCompMesh> MFMesh)`
- `static void TransferFromMultiPhysics(const TPZVec<TPZCompMesh *> &cmeshVec, TPZCompMesh *MFMesh)`
- `static void TransferFromMultiPhysics(TPZVec<TPZAutoPointer<TPZCompMesh> > &cmeshVec, TPZAutoPointer<TPZCompMesh> MFMesh)`
- `static void ShowShape(TPZVec<TPZCompMesh *> &cmeshVec, TPZCompMesh *MFMesh, TPZLinearAnalysis &analysis, const std::string &filename, TPZVec<int64_t> &equationindices)`
- `static void BuildHybridMesh(TPZCompMesh *cmesh, std::set<int> &MaterialIDs, std::set<int> &BCMaterialIds, int LagrangeMat, int InterfaceMat)`
- `static void UniformRefineCompMesh(TPZCompMesh *cMesh, int ndiv, bool isLagrMult=true)`
- `static void UniformRefineCompEl(TPZCompMesh *cMesh, int64_t indexEl, bool isLagrMult)`
- `static void AddWrap(TPZMultiphysicsElement *mfcel, int matskeleton, TPZStack< TPZStack<TPZMultiphysicsElement *,7> > &ListGroupEl)`
- `static void ComputeAtomicIndexes(TPZCompMesh *mesh, TPZVec<atomic_index> &indexes)`
