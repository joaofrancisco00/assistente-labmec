# TPZAdmChunkVector — API card

Generated from `Util/pzadmchunk.h` — do not edit by hand.

Include: `"pzadmchunk.h"` (in C++ code: `#include "pzadmchunk.h"`)

Public methods (exact declarations from the header):
- `TPZAdmChunkVector<T, EXP> & operator=(const TPZAdmChunkVector<T, EXP> &TPZAdmCh)`
- `TPZAdmChunkVector(const TPZAdmChunkVector<T, EXP> &AdmCh)`
- `TPZAdmChunkVector(int numberofchunks = DEFAULTNUMBEROFCHUNKS)`
- `virtual ~TPZAdmChunkVector()`
- `int AllocateNewElement()`
- `void SetFree(int index)`
- `inline int64_t NFreeElements() const`
- `void CompactDataStructure(CompactScheme type = CompactScheme::ALWAYS )`
- `inline int PrintFree(int i)`
- `void Resize(const int newsize)`
- `int ClassId() const override`
- `void Read(TPZStream& buf, void* context) override`
- `void Write(TPZStream& buf, int withclassid) const override`

Does NOT exist (common mistakes):
- Container returned by `gmesh->ElementVec()` (`TPZGeoEl *`), `gmesh->NodeVec()` (`TPZGeoNode`), `cmesh->ElementVec()` (`TPZCompEl *`) and `cmesh->ConnectVec()` (`TPZConnect`). Size: `.NElements()` (there is NO `size()`, `push_back`, `GetElementVector` or `begin()+i` arithmetic on indices). Access by index `vec[i]`; range-for works: `for (TPZGeoEl *gel : gmesh->ElementVec()) { if (!gel) continue; ... }`.
- Element slots can be empty (deleted or refined elements leave a free slot), so ALWAYS test `if (!gel) continue;` / `if (!cel) continue;` in the loop. New nodes: `int64_t id = gmesh->NodeVec().AllocateNewElement(); gmesh->NodeVec()[id].Initialize(coord, *gmesh);`.
