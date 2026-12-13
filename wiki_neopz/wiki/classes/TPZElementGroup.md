# TPZElementGroup — API card

Generated from `Mesh/pzelementgroup.h` — do not edit by hand.

Include: `"pzelementgroup.h"` (in C++ code: `#include "pzelementgroup.h"`)

Public methods (exact declarations from the header):
- `TPZElementGroup()`
- `TPZElementGroup(TPZCompMesh &mesh) : TPZRegisterClassId(&TPZElementGroup::ClassId), TPZCompEl(mesh,0), fElGroup(), fConnectIndexes()`
- `TPZElementGroup(TPZCompMesh &mesh, const TPZElementGroup &copy)`
- `virtual ~TPZElementGroup()`
- `virtual void AddElement(TPZCompEl *cel)`
- `virtual void Print(std::ostream &out = std::cout) const override`
- `void Unwrap(bool recursive = false)`
- `virtual int Dimension() const override`
- `bool NeedsComputing(const std::set<int> &matids) override`
- `void ReorderConnects()`
- `void ReorderConnects(TPZVec<int64_t> &connects)`
- `const TPZVec<TPZCompEl *> &GetElGroup()`
- `virtual int NConnects() const override`
- `void ExpandConnects()`
- `virtual void BuildCornerConnectList(std::set<int64_t> &connectindexes) const override`
- `virtual int64_t ConnectIndex(int i) const override`
- `virtual TPZCompEl *Clone(TPZCompMesh &mesh) const override`
- `virtual void SetConnectIndex(int inode, int64_t index) override`
- `virtual void LoadSolution() override`
- `virtual void LoadElementReference() override`
- `TPZVec<STATE> IntegrateSolution(const std::string &varname, const std::set<int> &matids) override`
- `virtual TPZVec<STATE> IntegrateSolution(int var) const override`
- `virtual void TransferMultiphysicsElementSolution() override`
- `virtual TPZCompEl *ClonePatchEl(TPZCompMesh &mesh, std::map<int64_t,int64_t> & gl2lcConMap, std::map<int64_t,int64_t> & gl2lcElMap) const override`
- `void GetCompElList(TPZStack<TPZCompEl*> &stck) override`
- `int NumberOfCompElementsInsideThisCompEl() override`
- `virtual void CreateGraphicalElement(TPZGraphMesh & graphmesh, int dimension) override`
- `virtual void Integrate(int variable, TPZVec<STATE> & value) override`
- `virtual void CalcStiff(TPZElementMatrixT<CSTATE> &ek,TPZElementMatrixT<CSTATE> &ef) override`
- `virtual void CalcStiff(TPZElementMatrixT<STATE> &ek,TPZElementMatrixT<STATE> &ef) override`
- `void EvaluateError(TPZVec<REAL> &errors, bool store_error) override`
- `bool HasMaterial(const std::set<int> &materialids) const override`
- `virtual void CalcResidual(TPZElementMatrixT<STATE> &ef) override`
- `int ComputeIntegrationOrder() const override`
- `virtual int ClassId() const override`
