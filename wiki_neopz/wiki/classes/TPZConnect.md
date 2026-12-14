# TPZConnect — API card

Generated from `Mesh/pzconnect.h` — do not edit by hand.

Include: `"pzconnect.h"` (in C++ code: `#include "pzconnect.h"`)

Public methods (exact declarations from the header):
- `TPZConnect()`
- `TPZConnect(const TPZConnect &copy)`
- `~TPZConnect()`
- `TPZConnect &operator=(const TPZConnect &con)`
- `virtual int ClassId() const override`
- `void Reset()`
- `int NDof(TPZCompMesh &mesh)`
- `int NDof() const`
- `unsigned char NState() const`
- `unsigned int NShape() const`
- `int64_t SequenceNumber() const`
- `void SetSequenceNumber(int64_t i)`
- `void SetOrder(int order, int64_t index = -1)`
- `void SetNState(int nstate)`
- `void SetNShape(int nshape)`
- `unsigned char Order() const`
- `bool IsCondensed() const`
- `unsigned char LagrangeMultiplier() const`
- `void SetLagrangeMultiplier(unsigned char mult)`
- `void SetCondensed(bool flag)`
- `void Print(const TPZCompMesh &mesh, std::ostream & out = std::cout)`
- `void Print(TPZCompMesh &mesh, TPZVec<REAL> &cp, std::ostream & out = std::cout)`
- `void ResetElConnected()`
- `void IncrementElConnected()`
- `void DecrementElConnected()`
- `int NElConnected() const`
- `template<class TVar> TPZDepend<TVar> *AddDependency(int64_t myindex, int64_t dependindex,TPZFMatrix<TVar> &depmat,int64_t ipos,int64_t jpos, int isize, int jsize)`
- `void RemoveDepend(int64_t myindex, int64_t dependindex)`
- `void RemoveDepend()`
- `int DependencyDepth(TPZCompMesh &mesh)`
- `int NumDepend() const`
- `int HasDependency()const`
- `int CheckDependency(int nshape, TPZCompMesh *mesh, int nstate)`
- `TPZDependBase *FirstDepend()`
- `void AddToList(int64_t myindex, TPZCompMesh &mesh, TPZStack<int64_t> &connectlist)`
- `void AddToList(int64_t myindex, TPZCompMesh &mesh, std::set<int64_t> &connectlist)`
- `void SetDependenceOrder(int64_t myindex, TPZCompMesh &mesh, int CurrentOrder,TPZVec<int64_t> &connectlist,TPZVec<int> &DependenceOrder)`
- `void ExpandShape(int64_t cind, TPZVec<int64_t> &connectlist, TPZVec<int> &blocksize, TPZFMatrix<REAL> &phi, TPZFMatrix<REAL> &dphi)`
- `void Write(TPZStream &buf, int withclassid) const override`
- `void Read(TPZStream &buf, void *context) override`
- `void CopyFrom(TPZConnect &orig,std::map<int64_t,int64_t> & gl2lcIdx)`
- `void BuildConnectList(int64_t index, std::set<int64_t> &indepconnectlist, std::set<int64_t> &depconnectlist, TPZCompMesh &mesh)`
- `static void BuildConnectList(TPZStack<int64_t> &connectlist, TPZVec<int64_t> &ConnectIndex, TPZCompMesh &mesh)`
- `static void BuildConnectList(std::set<int64_t> &connectlist, std::set<int64_t> &additional, TPZCompMesh &mesh)`
- `static void BuildDependencyOrder(TPZVec<int64_t> &connectlist, TPZVec<int> &DependenceOrder, TPZCompMesh &mesh)`

Does NOT exist (common mistakes):
- A connect is a group of shape functions (`#include "pzconnect.h"`): `TPZConnect &c = cel->Connect(i);` (same object as `cmesh->ConnectVec()[cel->ConnectIndex(i)]`). `c.SequenceNumber()` (block in the global system), `c.Order()`, `c.NShape()`, `c.NState()` (returns `unsigned char`: print it as `int(c.NState())`), `c.NDof()` (= NShape * NState), `c.IsCondensed()`, `c.HasDependency()` (hanging side constraint). Number of equations of the mesh: `cmesh->NEquations()`.
