# TPZCompElSide — API card

Generated from `Mesh/pzcompel.h` — do not edit by hand.

Include: `"pzcompel.h"` (in C++ code: `#include "pzcompel.h"`)

Public methods (exact declarations from the header):
- `TPZCompElSide() : fEl(0), fSide(-1)`
- `TPZCompElSide(const TPZCompElSide &celside) : fEl(celside.fEl), fSide(celside.fSide)`
- `TPZCompElSide(TPZCompEl *cel,int side) : fEl(cel), fSide(side)`
- `TPZCompElSide(int zero) : fEl(0), fSide(-1)`
- `TPZCompEl *Element() const`
- `operator bool() const`
- `void SetElement(TPZCompEl* el)`
- `int Side() const`
- `void SetSide(int side)`
- `int Exists() const`
- `TPZGeoElSide Reference() const`
- `void HigherLevelElementList(TPZStack<TPZCompElSide> &elsidevec, int onlyinterpolated, int removeduplicates)`
- `void HigherDimensionElementList(TPZStack<TPZCompElSide> &elsidevec, int onlyinterpolated, int removeduplicates)`
- `void ConnectedElementList(TPZStack<TPZCompElSide> &elsidevec,int onlyinterpolated, int removeduplicates)`
- `void EqualLevelElementList(TPZStack<TPZCompElSide> &elsidevec, int onlyinterpolated, int removeduplicates)`
- `TPZCompElSide LowerLevelElementList(int onlyinterpolated)`
- `static void RemoveDuplicates(TPZStack<TPZCompElSide> &elvec)`
- `static void RemoveConnectDuplicates(TPZStack<TPZCompElSide> &expandvec)`
- `void ExpandConnected(TPZStack<TPZCompElSide> &expandvec,int onlyinterpolated)`
- `TPZCompElSide LowerIdElementList(TPZCompElSide &expandvec,int onlyinterpolated)`
- `void SplitConnect(const TPZCompElSide& right) const`
- `int64_t ConnectIndex() const`
- `bool operator != (const TPZCompElSide &other)`
- `bool operator == (const TPZCompElSide &other)`
