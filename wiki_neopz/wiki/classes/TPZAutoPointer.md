# TPZAutoPointer — API card

Generated from `Util/tpzautopointer.h` — do not edit by hand.

Include: `"tpzautopointer.h"` (in C++ code: `#include "tpzautopointer.h"`)

Public methods (exact declarations from the header):
- `TPZAutoPointer() : fRef(new TPZReference())`
- `~TPZAutoPointer()`
- `TPZAutoPointer(T *obj) : fRef(new TPZReference(obj))`
- `template<class T2> TPZAutoPointer(T2 *obj)`
- `TPZAutoPointer(const TPZAutoPointer<T> &copy) : fRef(copy.fRef)`
- `TPZAutoPointer(TPZAutoPointer<T> &&rval) : fRef(rval.fRef)`
- `TPZAutoPointer &operator=(TPZAutoPointer<T> &&rval)`
- `TPZAutoPointer &operator=(const TPZAutoPointer<T> &copy)`
- `TPZAutoPointer &operator=(T *rval)`
- `template<class T2> TPZAutoPointer(const TPZAutoPointer<T2> &other)`
- `template<class T2> TPZAutoPointer &operator=(const TPZAutoPointer<T2> &other)`
- `template<class T2> TPZAutoPointer &operator=(T2 *other)`
- `operator T&()`
- `T& operator *() const`
- `T *operator->() const`
- `inline void ReallocForNuma([[maybe_unused]] int node)`
- `bool operator==(const TPZAutoPointer<T> &b)`
- `bool operator!=(const TPZAutoPointer<T> &b)`
- `operator bool() const`
- `operator bool()`
- `int Count() const`

Does NOT exist (common mistakes):
- Reference-counted smart pointer (`#include "tpzautopointer.h"`) used in NeoPZ primarily for shared global matrices (`TPZAutoPointer<TPZMatrix<STATE>> mat = new TPZFMatrix<STATE>(3, 3, 0.0);`) and structural matrices/solvers. By contrast, materials (`new TPZMatPoisson<STATE>(id, dim)`) and boundary conditions (`TPZBndCondT<STATE> *bc = mat->CreateBC(mat, bcId, 0, val1, val2);`) passed to `cmesh->InsertMaterialObject(...)` are raw heap pointers whose sole ownership transfers directly to `TPZCompMesh` (the mesh deletes them in its destructor — NEVER allocate materials on the stack and NEVER wrap them in `TPZAutoPointer`). Keep illustrative snippets minimal (3-6 self-contained lines, NO `...` placeholders and NO mesh-generation boilerplate).
