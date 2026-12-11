# TPZGeoElSide — API card

Generated from `Mesh/pzgeoelside.h` — do not edit by hand.

Include: `"pzgeoelside.h"` (in C++ code: `#include "pzgeoelside.h"`)

Public methods (exact declarations from the header):
- `~TPZGeoElSideIndex()`
- `TPZGeoElSideIndex()`
- `TPZGeoElSideIndex(TPZGeoEl *gel,int side)`
- `TPZGeoElSideIndex(int64_t gelindex,int side)`
- `TPZGeoElSideIndex(const TPZGeoElSide &side)`
- `TPZGeoElSideIndex(const TPZGeoElSideIndex &cp)`
- `TPZGeoElSideIndex * Clone()`
- `TPZGeoElSideIndex &operator= (const TPZGeoElSideIndex &A )`
- `operator bool() const`
- `bool operator==(const TPZGeoElSideIndex &copy)`
- `int Side() const`
- `void SetSide(int side)`
- `TPZGeoEl *Element(const TPZGeoMesh *mesh) const`
- `void SetElement(TPZGeoEl* geoel)`
- `int64_t ElementIndex() const`
- `void SetElementIndex(int64_t i)`
- `int ClassId() const override`
- `void Read(TPZStream &buf, void *context) override`
- `void Write(TPZStream &buf, int withclassid) const override`

Does NOT exist (common mistakes):
- `Element()` takes **0 arguments**: write `TPZGeoEl *el = side.Element();` (NEVER `side.Element(gmesh)`!).
- To iterate over all geometric neighbors of `(gel, side)`: `TPZGeoElSide start(gel, side); TPZGeoElSide neigh = start.Neighbour(); while (neigh != start) { TPZGeoEl *nel = neigh.Element(); int nside = neigh.Side(); neigh = neigh.Neighbour(); }`.
