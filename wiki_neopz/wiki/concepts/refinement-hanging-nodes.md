---
type: concept
status: draft
updated: 2026-07-02
confidence: medium
evidence-commit: 6ffd38b12
tags:
  - fem
  - neopz
  - adaptivity
---

# h-refinement, refinement patterns & hanging nodes

**Idea.** Subdivide elements (h-refinement) possibly non-uniformly → "hanging" nodes on interfaces between refinement levels; conformity restored by constraining hanging DOFs to coarse-side DOFs (dependency/constraint matrices), or by pattern-conforming closures.

**In NeoPZ (distinctive design).** *Runtime-defined refinement patterns*: `Refine/TPZRefPattern.h` + `TPZRefPatternDataBase` + 71 `.rpt` data files (`Refine/RefPatterns/`) describe father→sons subdivisions as little meshes; `TPZGeoElRefPattern<TGeo>` applies them ([[TPZGeoMesh]]). Uniform refinement via per-topology `TPZRef*` classes. Hanging-node constraints live on connects: `TPZConnect` dependency matrices ([[TPZCompMesh]]), built by `TPZInterpolatedElement` restraint logic; validated by `TestHangingNode`, `TestCondensedSpace` ("Constrained Space"), and a refinement suite [agent]. README claims hp-adaptivity + hanging-node support as headline features [repo:README.md:16-19].

**Invariants to check (Phase 4).** Dependency closure (no chains left unresolved / recursive dependencies resolved before assembly); shape restraints consistent with hierarchical basis (side order matching); geometric compatibility of patterns (sons partition father exactly); H(div)/H(curl) restraints under refinement (vector traces!) — is that supported/tested?

**Entry points (public API).** Uniform refinement of a whole `TPZGeoMesh`: `TPZGenSpecialGrid::UniformRefinement(nUniformRefs, gmesh, dimelfordivision, allmaterial=true, matidtodivided=0)` — `Pre/TPZGenSpecialGrid.h` [repo:47]. It needs **at least 3 arguments** — the third is the dimension of the elements to divide (pass the mesh `Dimension()`, e.g. `UniformRefinement(nDiv, gmesh, dim)`); `UniformRefinement(n, gmesh)` with 2 args does not compile. One-shot alternative: `TPZCheckGeom checker(gmesh); checker.UniformRefine(nDiv);` — `Mesh/pzcheckgeom.h` [repo:56]. Note that `TPZGeoMesh` itself has NO `UniformRefine` method — always use `TPZCheckGeom` or `TPZGenSpecialGrid`.

**Safe Local Refinement (`TPZGeoEl::Divide`).** NEVER put `gmesh->ElementVec().NElements()` or `gmesh->NElements()` inside the `for` loop condition while calling `gel->Divide(subels)`: `Divide()` appends newly created child elements to the end of `ElementVec()`, causing an **infinite loop** (especially when refining around a corner/point, since one child always still contains that point!). Always freeze `const int64_t nel = gmesh->NElements();` **before** each refinement level and skip parents with `if (!gel || gel->HasSubElement()) continue;`:

```cpp
#include "pzgmesh.h"
#include "pzgeoel.h"
#include "pzmanvector.h"

for (int level = 0; level < nLevels; ++level) {
    const int64_t nel = gmesh->NElements(); // MUST freeze before dividing!
    for (int64_t el = 0; el < nel; ++el) {
        TPZGeoEl *gel = gmesh->ElementVec()[el];
        if (!gel || gel->HasSubElement()) continue;
        // check criterion (e.g., vertex near origin)
        bool shouldRefine = false;
        TPZManVector<REAL, 3> coord(3, 0.);
        for (int i = 0; i < gel->NNodes(); ++i) {
            gel->NodePtr(i)->GetCoordinates(coord);
            if (std::abs(coord[0]) < 1e-12 && std::abs(coord[1]) < 1e-12) {
                shouldRefine = true;
                break;
            }
        }
        if (shouldRefine) {
            TPZManVector<TPZGeoEl *> subels;
            gel->Divide(subels); // takes TPZVec<TPZGeoEl*>&, NEVER an int!
        }
    }
}
```

**Reference anchors.** Devloo's early adaptivity papers (Devloo–Oden 1987-89 line); Demkowicz hp book (constrained approximation); Šolín et al. as contrast.

Related: [[TPZGeoMesh]] · [[TPZCompMesh]] · [[shape-functions]] · [[hp-adaptivity]]
