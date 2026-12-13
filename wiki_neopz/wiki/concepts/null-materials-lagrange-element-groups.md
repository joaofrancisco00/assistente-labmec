# Null materials, Lagrange multipliers, TPZGeoElBC and element groups

The research codes of the lab (mixed and hybrid formulations, multiphysics)
use a small set of helper classes around the physical material. This page
says which one to use when; the exact declarations are in the API cards
(`classes/TPZNullMaterial.md`, `TPZNullMaterialCS.md`,
`TPZLagrangeMultiplierCS.md`, `TPZGeoElBC.md`, `TPZElementGroup.md`,
`TPZCondensedCompElT.md`, `TPZMatCombinedSpacesT.md`). Complete, verified
program: `flows/hybrid-mixed-lagrange-condensation-complete-recipe.md`.

## Which material for elements that only carry unknowns

| where the element lives | class | header |
|---|---|---|
| an **atomic** mesh (`TPZCompMesh` of one space: the H(div) flux mesh, the L2 pressure mesh, a mesh of interface multipliers) | `TPZNullMaterial<STATE>(matid, dim, nstate)` | `"TPZNullMaterial.h"` |
| the **multiphysics** mesh (`TPZMultiphysicsCompMesh`) | `TPZNullMaterialCS<STATE>(matid, dim, nstate)` | `"TPZNullMaterialCS.h"` |
| the multiphysics mesh, on **interface** elements that couple two sides (hybridization: flux of the left element = flux of the right element = multiplier) | `TPZLagrangeMultiplierCS<STATE>(matid, dim, nstate)`; `SetMultiplier(value)` sets the coefficient of the coupling term (default 1) | `"TPZLagrangeMultiplierCS.h"` |

- `TPZNullMaterial` derives from `TPZMatBase<TVar, TPZMatSingleSpaceT<TVar>>`
  and `TPZNullMaterialCS` from `TPZMatBase<TVar, TPZMatCombinedSpacesT<TVar>>`.
  A multiphysics mesh needs `TPZMatCombinedSpacesT` materials, so putting a
  `TPZNullMaterial` there is wrong; each atomic mesh needs its own
  `TPZNullMaterial` with the same material id.
- Null materials contribute nothing: they only make the mesh create the
  elements (and their connects) of that material id.
- `TPZLagrangeMultiplierCS` does contribute: it is the coupling term
  between the two sides of an interface (it also implements
  `TPZMatInterfaceCombinedSpaces`). Its elements are
  `TPZMultiphysicsInterfaceElement`s built between two `TPZCompElSide`s.
- With `TPZHDivApproxCreator` you do **not** create any of these by hand:
  `SetHybridType(HybridizationType::EStandard)` makes the creator insert the
  `TPZNullMaterialCS` and `TPZLagrangeMultiplierCS` materials and the
  interface elements (see `Pre/TPZApproxCreator.cpp`). Create them yourself
  only when you build the atomic meshes by hand.

## TPZGeoElBC: boundary or interface elements on element sides

`TPZGeoElBC(TPZGeoElSide gelside, int matid)` (or
`TPZGeoElBC(TPZGeoEl *gel, int side, int matid)`, header `"pzgeoelbc.h"`)
creates a lower-dimensional geometric element on that side, with that
material id, already connected to its neighbours. Typical loop: for every
volume element, for every side of dimension `dim-1`, keep the sides with
`gelside.Neighbour() == gelside` (no neighbour: the side is on the
boundary), classify them by `gelside.CenterX(x)` and call `TPZGeoElBC`.
Loop up to the element count taken **before** the loop: `TPZGeoElBC`
appends elements to the mesh.

## Element groups and static condensation

- `TPZElementGroup` (`"pzelementgroup.h"`) is a computational element that
  holds several elements (`AddElement`), typically a volume element plus
  the interface/boundary elements around it, so that they are assembled as
  one element.
- `TPZCondensedCompElT<STATE>(TPZCompEl *ref, bool keepmatrix = true)`
  (`"pzcondensedcompel.h"`) wraps an element or a group and condenses its
  internal equations: the global system keeps only the external connects.
  `ReferenceCompEl()` returns the wrapped element.
- Usually this is done for the whole mesh: `TPZHDivApproxCreator::SetShouldCondense(true)`
  (the default of `TPZApproxCreator` is `true`), or by hand with
  `TPZCompMeshTools::GroupElements(cmesh)` followed by
  `TPZCompMeshTools::CondenseElements(cmesh, lagrangeLevelNotCondensed, keepmatrix)`
  or `TPZCompMeshTools::CreatedCondensedElements(cmesh, keepOneLagrangian, keepmatrix)`.
  `TPZCompMeshTools::UnCondensedElements` / `UnGroupElements` undo it.
- After `Solve()` the internal unknowns are recovered automatically from the
  condensed elements (with `keepmatrix = true`), so post-processing works as usual.

## Boundary conditions of the mixed formulation

In `TPZMixedDarcyFlow` (and the other mixed materials) type 0 imposes the
pressure (weakly) and type 1 imposes the normal flux. **No-flow is a type-1
condition with value 0 on boundary elements.** In the plain (non-hybridized)
mixed space a boundary side left without a boundary element behaves as
pressure = 0, not as no-flow: in the reference problem (p = 1 - x, no-flow on
top and bottom) the L2 pressure error goes from 1e-12 to 0.30 when the top
and bottom boundary elements are omitted. Create a boundary element (with
`createBoundEls=true` or `TPZGeoElBC`) on every boundary side and give each
of them a condition.

`TPZGeoMeshTools::CreateGeoMeshOnGrid(..., createBoundEls=true)` numbers the
2D boundary material ids in the order **bottom, right, top, left**
(`matIds = {domain, bottom, right, top, left}`).
