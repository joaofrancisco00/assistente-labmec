# TPZMultiphysicsInterfaceElement — API card

Generated from `Mesh/TPZMultiphysicsInterfaceEl.h` — do not edit by hand.

Include: `"TPZMultiphysicsInterfaceEl.h"` (in C++ code: `#include "TPZMultiphysicsInterfaceEl.h"`)

Public methods (exact declarations from the header):
- `TPZMultiphysicsInterfaceElement()`
- `TPZMultiphysicsInterfaceElement(TPZCompMesh &mesh, TPZGeoEl *ref, TPZCompElSide left, TPZCompElSide right)`
- `TPZMultiphysicsInterfaceElement(TPZCompMesh &mesh, TPZGeoEl *ref)`
- `TPZMultiphysicsInterfaceElement(TPZCompMesh &mesh, const TPZMultiphysicsInterfaceElement &copy)`
- `TPZMultiphysicsInterfaceElement(TPZCompMesh &mesh, const TPZMultiphysicsInterfaceElement &copy, std::map<int64_t,int64_t> & gl2lcConMap, std::map<int64_t,int64_t> & gl2lcElMap)`
- `virtual TPZCompEl *Clone(TPZCompMesh &mesh) const override`
- `virtual TPZCompEl *ClonePatchEl(TPZCompMesh &mesh, std::map<int64_t,int64_t> & gl2lcConMap, std::map<int64_t,int64_t> & gl2lcElMap) const override`
- `void IncrementElConnected()`
- `virtual ~TPZMultiphysicsInterfaceElement()`
- `void ComputeSideTransform(TPZManVector<TPZCompElSide> &Neighbor, TPZManVector<TPZTransform<> > &transf)`
- `void MapQsi(TPZManVector<TPZCompElSide> &Neighbor, TPZVec<REAL> &qsi, TPZVec<REAL> &NeighIntPoint)`
- `void SetLeftRightElement(const TPZCompElSide &leftel, const TPZCompElSide &rightel)`
- `void SetLeftRightElementIndices(const TPZVec<int64_t> &lefindices, const TPZVec<int64_t> &rightindices)`
- `void GetLeftRightElement(TPZCompElSide &leftel, TPZCompElSide &rightel)`
- `void GetLeftRightElementIndices(TPZVec<int64_t> &leftindices, TPZVec<int64_t> &rightindices)`
- `virtual void SetConnectIndex(int inode, int64_t index) override`
- `virtual int NConnects() const override`
- `virtual int64_t ConnectIndex(int i) const override`
- `virtual int Dimension() const override`
- `void CalcStiff(TPZElementMatrixT<STATE> &ek, TPZElementMatrixT<STATE> &ef) override`
- `void CalcStiff(TPZElementMatrixT<STATE> &ef)`
- `void CreateIntegrationRule()`
- `const TPZIntPoints & GetIntegrationRule() const override`
- `virtual int ComputeIntegrationOrder() const override`
- `void InitializeElementMatrix(TPZElementMatrix &ek, TPZElementMatrix &ef) override`
- `void InitializeElementMatrix(TPZElementMatrix &ef) override`
- `TPZCompElSide Left() const`
- `TPZCompEl *RightElement() const`
- `TPZCompEl *LeftElement() const`
- `void ComputeCenterNormal(TPZVec<REAL> &normal) const`
- `virtual void Print(std::ostream &out = std::cout) const override`
- `void InitMaterialData(TPZMaterialDataT<STATE> &center_data, std::map<int,TPZMaterialDataT<STATE>> &data_left, std::map<int,TPZMaterialDataT<STATE>> &data_right)`
- `void InitMaterialData(TPZMaterialDataT<CSTATE> &center_data, std::map<int,TPZMaterialDataT<CSTATE>> &data_left, std::map<int,TPZMaterialDataT<CSTATE>> &data_right)`
- `virtual void ComputeRequiredData(TPZMaterialDataT<STATE> &data, TPZVec<REAL> &point)`
- `virtual void ComputeRequiredData(TPZMaterialDataT<CSTATE> &data, TPZVec<REAL> &point)`
- `void ComputeSideTransform(TPZCompElSide &Neighbor, TPZTransform<> &transf)`
- `TPZCompElSide Right() const`
- `virtual int nmeshes()`
- `virtual void BuildCornerConnectList(std::set<int64_t> &connectindexes) const override`
- `virtual void Solution(TPZVec<REAL> &qsi,int var,TPZVec<STATE> &sol) override`
- `virtual void Solution(TPZVec<REAL> &qsi,int var,TPZVec<CSTATE> &sol) override`
- `virtual void CreateGraphicalElement(TPZGraphMesh &grmesh, int dimension) override`
- `virtual int NumberOfCompElementsInsideThisCompEl() override`
- `virtual int ClassId() const override`
- `virtual void EvaluateError(TPZVec<REAL> &, bool store_error) override`
