---
type: concept
status: verified
updated: 2026-12-11
confidence: high
tags:
  - neopz
---

# Boundary conditions of TPZMatPoisson (CreateBC types, val1, val2, penalty)

`TPZBndCondT<STATE> *bc = mat->CreateBC(mat, bcMatId, type, val1, val2);` with
`TPZFMatrix<STATE> val1(1, 1, 0.)` and `TPZManVector<STATE, 1> val2 = {value};`
(a `TPZFMatrix` val2 does not compile). What `TPZMatPoisson::ContributeBC` does
with each type:

| type | Condition | val2 | val1 |
|---|---|---|---|
| 0 | Dirichlet u = val2[0] | prescribed value | not used |
| 1 | Neumann, flux k du/dn = val2[0] | prescribed flux (added to the load vector) | not used |
| 2 | not usable in TPZMatPoisson | — | — |

- **Dirichlet is imposed by penalty**: the boundary integral is multiplied by
  `TPZMaterial::fBigNumber`, a member of the DOMAIN material (default 1e11 in
  double precision). To change it, call the public setter on the domain material:
  `mat->SetBigNumber(1e8);` (`mat->BigNumber()` reads it). A lower value improves
  the conditioning but imposes the value less exactly.
- **Type 2** in `TPZMatPoisson` multiplies `fBigNumber` by val1 and then falls into
  a "not implemented" branch: it is not a Robin condition. For Robin/mixed data
  (a u + k du/dn = g) derive your own material from `TPZMatPoisson<STATE>` and
  override `ContributeBC`.
- Position-dependent data: `bc->SetForcingFunctionBC(g, pOrder)` with
  `g(const TPZVec<REAL> &x, TPZVec<STATE> &val, TPZFMatrix<STATE> &deriv)`.
- A pure Neumann problem is singular (u is defined up to a constant): fix the
  value at one point (a point boundary element with type 0) and make sure the
  data is compatible.

Related: [[TPZMatPoisson]] · [[TPZBndCondT]]
