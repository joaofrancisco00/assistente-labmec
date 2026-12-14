# TPZMultiphysicsElement — API card

Generated from `Mesh/pzmultiphysicselement.h` — do not edit by hand.

Include: `"pzmultiphysicselement.h"` (in C++ code: `#include "pzmultiphysicselement.h"`)

Public methods (exact declarations from the header):
- `TPZMultiphysicsElement() : TPZCompEl()`
- `TPZMultiphysicsElement(TPZCompMesh &mesh, TPZGeoEl *ref) : TPZCompEl(mesh, ref)`
- `TPZMultiphysicsElement(TPZCompMesh &mesh, const TPZMultiphysicsElement &copy)`
- `virtual ~TPZMultiphysicsElement()`
- `virtual void AddElement(TPZCompEl *cel, int64_t mesh) = 0`
- `virtual void AddElement(const TPZCompElSide &cel, int64_t mesh) = 0`
- `virtual TPZCompEl *Element(int64_t mesh) = 0`
- `virtual TPZVec<TPZCompElSide> &ElementVec() = 0`
- `virtual TPZCompEl *ReferredElement(int64_t mesh) = 0`
- `virtual int64_t NMeshes() = 0`
- `virtual void SetConnectIndexes(TPZVec<int64_t> &indexes) = 0`
- `void GetConnectMeshPairs(TPZVec<std::pair<int64_t,int>> &connectpairs)`
- `virtual void AffineTransform(TPZVec<TPZTransform<> > &trVec) const = 0`
- `virtual void InitMaterialData(TPZVec<TPZMaterialDataT<STATE>> &dataVec, TPZVec<int64_t> *indices = 0) = 0`
- `virtual void InitMaterialData(TPZVec<TPZMaterialDataT<CSTATE>> &dataVec, TPZVec<int64_t> *indices = 0) = 0`
- `virtual void InitMaterialData(std::map<int,TPZMaterialDataT<STATE>> &dataVec, TPZVec<int64_t> *indices = 0) = 0`
- `virtual void InitMaterialData(std::map<int,TPZMaterialDataT<CSTATE>> &dataVec, TPZVec<int64_t> *indices = 0) = 0`
- `virtual void ComputeRequiredData(TPZVec<REAL> &point, TPZVec<TPZTransform<> > &trvec, TPZVec<TPZMaterialDataT<STATE>> &datavec)`
- `virtual void ComputeRequiredData(TPZVec<REAL> &point, TPZVec<TPZTransform<> > &trvec, TPZVec<TPZMaterialDataT<CSTATE>> &datavec)`
- `virtual void ComputeRequiredData(TPZVec<REAL> &point, TPZVec<TPZTransform<> > &trvec, std::map<int, TPZMaterialDataT<STATE>> &datavec)`
- `virtual void ComputeRequiredData(TPZVec<REAL> &point, TPZVec<TPZTransform<> > &trvec, std::map<int, TPZMaterialDataT<CSTATE>> &datavec)`
- `virtual void ComputeRequiredData(TPZMaterialDataT<STATE> &data, TPZVec<REAL> &qsi)`
- `virtual void ComputeRequiredData(TPZMaterialDataT<CSTATE> &data, TPZVec<REAL> &qsi)`
- `void EvaluateError(TPZVec<STATE> &errors, bool store_error) override`
- `virtual void CalcStiff(TPZElementMatrixT<STATE> &ek,TPZElementMatrixT<STATE> &ef) override = 0`
- `virtual void CreateGraphicalElement(TPZGraphMesh &grmesh, int dimension) override =0`
- `void CreateInterfaces()`
- `bool ExistsInterface(int side)`
- `TPZMultiphysicsInterfaceElement * CreateInterface(int side)`
- `void RemoveInterfaces()`
- `void RemoveInterface(int side)`
- `virtual const TPZIntPoints &GetIntegrationRule() const override = 0`
- `virtual TPZIntPoints &GetIntegrationRule() = 0`
- `virtual void InitializeIntegrationRule() override = 0`
- `virtual void PolynomialOrder(TPZVec<int> &order) const = 0`
- `virtual int ComputeIntegrationOrder() const override`
- `virtual void BuildCornerConnectList(std::set<int64_t> &connectindexes) const override`
- `virtual void TransferMultiphysicsElementSolution() override`
- `virtual void SetActiveApproxSpaces(TPZVec<int> & active_approx_space)`
- `virtual TPZManVector<int,5> & GetActiveApproxSpaces()`
- `virtual bool IsActiveApproxSpaces(int space_index)`
- `virtual void Solution(TPZVec<REAL> &qsi,int var,TPZVec<STATE> &sol) override = 0`
- `virtual void Solution(TPZVec<REAL> &qsi,int var,TPZVec<CSTATE> &sol) override = 0`
