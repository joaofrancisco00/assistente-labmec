---
type: concept
status: verified
updated: 2026-12-11
confidence: high
tags:
  - neopz
---

# Integration order and non-polynomial data

NeoPZ chooses the quadrature of each element from the polynomial order of its
shape functions plus the order the material asks for
(`TPZMatSingleSpace::IntegrationRuleOrder(elPMaxOrder)`). The data functions
carry their own polynomial order, and that is the simple way to integrate a
non-polynomial source or boundary datum more accurately:

| Data | Call | 2nd argument |
|---|---|---|
| domain source | `mat->SetForcingFunction(f, pOrder)` | order used for the source |
| boundary datum | `bc->SetForcingFunctionBC(g, pOrder)` | order used on the boundary |
| exact solution (errors) | `an.SetExact(u, pOrder)` / `mat->SetExactSol(u, pOrder)` | order of the error integration |

```cpp
// f = 2 pi^2 sin(pi x) sin(pi y) is not a polynomial: ask for a richer rule
mat->SetForcingFunction(
    [](const TPZVec<REAL> &x, TPZVec<STATE> &f) {
        f[0] = 2. * M_PI * M_PI * std::sin(M_PI * x[0]) * std::sin(M_PI * x[1]);
    },
    6);
```

- `pOrder` 0 or 1 is enough for constant or linear data; for trigonometric or
  exponential data use 4 to 8.
- Raising the element order (`SetDefaultOrder`, `PRefine`) also raises the
  quadrature, but adds unknowns: it is a discretisation change, not an
  integration setting.
- A custom material can override `IntegrationRuleOrder(int elPMaxOrder) const`
  and return `elPMaxOrder + extra`.

Related: [[quadrature]] · [[TPZMatPoisson]]
