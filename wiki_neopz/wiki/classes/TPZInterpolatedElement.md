# TPZInterpolatedElement — API card

Generated from `Mesh/pzintel.h` — do not edit by hand.

Include: `"pzintel.h"` (in C++ code: `#include "pzintel.h"`)

Public methods (exact declarations from the header):
- `TPZInterpolatedElement(TPZCompMesh &mesh, TPZGeoEl *reference)`
- `TPZInterpolatedElement(TPZCompMesh &mesh, const TPZInterpolatedElement &copy)`
- `TPZInterpolatedElement ( TPZCompMesh &mesh, const TPZInterpolatedElement &copy, std::map<int64_t,int64_t> & gl2lcElMap)`
- `TPZInterpolatedElement()`
- `virtual ~TPZInterpolatedElement()`
- `virtual void SetCreateFunctions(TPZCompMesh *mesh) override`
- `int ClassId() const override`
- `void Write(TPZStream &buf, int withclassid) const override`
- `void Read(TPZStream &buf, void *context) override`
- `virtual void Print(std::ostream &out = std::cout) const override`
- `virtual void ShortPrint(std::ostream &out = std::cout) const override`
- `int NShapeF() const override`
- `int NSideShapeF(int side) const`
- `virtual int NSideConnects(int iside) const override = 0`
- `virtual int SideConnectLocId(int icon,int is) const override = 0`
- `virtual int MidSideConnectLocId(int is) const`
- `virtual TPZConnect &MidSideConnect(int is) const`
- `int64_t SideConnectIndex(int icon,int is) const`
- `TPZConnect &SideConnect(int icon,int is)`
- `virtual int Dimension() const override = 0`
- `virtual int NCornerConnects() const = 0`
- `virtual int NConnects() const override = 0`
- `virtual void BuildCornerConnectList(std::set<int64_t> &connectindexes) const override`
- `virtual void GetInterpolationOrder(TPZVec<int> &ord) = 0`
- `virtual int PreferredSideOrder(int iside) = 0`
- `int AdjustPreferredSideOrder(int side, int order)`
- `virtual int EffectiveSideOrder(int side) const = 0`
- `bool VerifyConstraintConsistency(int side, TPZCompElSide large) const`
- `virtual void SetConnectIndex(int i, int64_t connectindex) override = 0`
- `virtual void SetIntegrationRule(int order) override`
- `virtual void SetPreferredOrder(int order) override = 0`
- `virtual void SetSideOrder(int side, int order) = 0`
- `virtual void ForceSideOrder(int side, int order)`
- `virtual void SideShapeFunction(int side, TPZVec<REAL> &point, TPZFMatrix<REAL> &phi, TPZFMatrix<REAL> &dphi) override = 0`
- `virtual REAL CompareElement(int var, char *matname) override`
- `void Divide(int64_t index,TPZVec<int64_t> &sub,int interpolatesolution = 0) override`
- `void PRefine(int order) override`
- `virtual void RestrainSide(int side, TPZInterpolatedElement *neighbour, int neighbourside)`
- `virtual void RemoveSideRestraintsII(MInsertMode mode)`
- `virtual void RemoveSideRestraintWithRespectTo(int side, const TPZCompElSide &neighbour)`
- `void RecomputeRestraints(int side)`
- `virtual void AddShapeRestraint(TPZOneShapeRestraint restraint) override`
- `virtual void BuildTransferMatrix(TPZInterpolatedElement &coarsel, TPZTransform<> &t, TPZTransfer<STATE> &transfer)`
- `virtual int64_t CreateMidSideConnect(int side)`
- `virtual void IdentifySideOrder(int side)`
- `void CheckConstraintConsistency(int side)`
- `void CheckConstraintConsistency()`
- `virtual int CheckElementConsistency()`
- `int CompareShapeF(int sides, int sidel, TPZFMatrix<REAL> &phis, TPZFMatrix<REAL> &dphis, TPZFMatrix<REAL> &phil, TPZFMatrix<REAL> &dphil, TPZTransform<> &transform)`
- `virtual TPZTransform<> TransformSideToElement(int side) = 0`
- `virtual void SetInterface(int , int64_t )`
- `virtual int Interface(int )`
- `virtual int CanHaveInterface()`
- `virtual void DeleteInterfaces()`
- `REAL MeanSolution(int var)`
- `template<class TVar> void CalcIntegral(TPZElementMatrixT<TVar> &ef)`

Does NOT exist (common mistakes):
- H1 computational element (`#include "pzintel.h"`). p-refinement of one element: `auto *intel = dynamic_cast<TPZInterpolatedElement *>(cel); if (intel) intel->PRefine(newOrder);` and, after the loop, `cmesh->ExpandSolution();` before assembling again (the number of equations grows). Current order: `intel->GetPreferredOrder()`. The neighbours' shared sides get the compatible order automatically.
