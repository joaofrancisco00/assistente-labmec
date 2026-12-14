# Linear elasticity setup and small mesh queries

How to give the elastic constants, the body force and a different boundary
condition to each side with `TPZElasticity2D` / `TPZElasticity3D`. The page
also covers three small queries that are easy to guess wrong: element area,
the integral of a field, and the value at a point. Everything here is taken
from `Material/Elasticity/*.cpp` and `Mesh/*.h`, and the recipe
`cantilever-beam-plate-complete-recipe.md` runs it against analytic values.

## Elastic constants: constructor only

| Material | Constructor | Notes |
|---|---|---|
| `TPZElasticity2D` (`"Elasticity/TPZElasticity2D.h"`) | `TPZElasticity2D(int id, STATE E, STATE nu, STATE fx, STATE fy, int planestress = 1)` | `planestress` 1 = plane stress, 0 = plane strain. `fx, fy` = body force per unit area. Thickness is 1. |
| `TPZElasticity3D` (`"Elasticity/TPZElasticity3D.h"`) | `TPZElasticity3D(int nummat, STATE E, STATE poisson, TPZVec<STATE> &force, STATE preStressXX = 0., STATE preStressYY = 0., STATE preStressZZ = 0.)` | `force` has 3 entries (body force per unit volume) and must be an lvalue (`TPZManVector<STATE, 3> force = {0., 0., -g};`). |

These methods **do not exist** in NeoPZ:

- `SetYoungModulus`;
- `SetPoissonRatio`;
- `SetThickness`;
- `SetE`;
- `SetNu`;
- `SetDensity`;
- `SetGravity`.

Pass E, nu and the body force in the constructor. In 2D, `SetBodyForce(fx, fy)` exists, and so do
`SetPlaneStress()` / `SetPlaneStrain()`. `SetElasticity(E, nu)` exists too, but it does **not**
reach the constitutive law: with the 1-argument constructor the stresses come out zero, so do
not use that pair. Self-weight is a body force: `fy = -rho * g` (2D) or `force[2] = -rho * g` (3D).

## Boundary condition types (`mat->CreateBC(mat, id, type, val1, val2)`)

`val1` is `TPZFMatrix<STATE>` 2x2 in 2D (3x3 in 3D). `val2` has 2 entries in 2D (3 in 3D):
one per displacement component, never 1 as in Poisson.

| Type | Meaning | `val2` | `val1` |
|---|---|---|---|
| 0 | Dirichlet: imposed displacement (clamped when zero) | (ux, uy[, uz]) | unused |
| 1 | Neumann: imposed traction per unit length/area; zero = free side | (tx, ty[, tz]) | unused |
| 2 | Mixed (springs): traction + `val1` * u | (tx, ty[, tz]) | spring matrix |
| 3 | Roller / symmetry: zero displacement in the directions where `val2` is non-zero | e.g. (1, 0) fixes ux, (0, 1) fixes uy | unused |
| 4 | Stress field on the side: traction = `val1` * normal | unused | stress tensor |
| 5, 6 (3D) | Dirichlet on x only / y only | value in `val2[0]` / `val2[1]` | unused |

- **A side without a boundary condition** behaves as a free side (zero traction). An explicit
  type 1 with zero `val2` gives the same result.
- **Point load at the tip of a beam:** spread it as a traction on the end side, `ty = -P / H`.
- **Side ids in `CreateGeoMeshOnGrid`:** in 2D the boundary ids come in the order
  bottom, right, top, left: `matIds = {EDomain, EBottom, ERight, ETop, ELeft}`.

## Post-processing names

| Material | Variable names |
|---|---|
| `TPZElasticity2D` | `"Displacement"` (3 entries), `"SigmaX"`, `"SigmaY"`, `"TauXY"`, `"Stress"`, `"Strain"`, `"SigmaZ"`, `"Pressure"`, `"MaxStress"` |
| `TPZElasticity3D` | `"Displacement"`, `"DisplacementX/Y/Z"`, `"PrincipalStress"`, `"VonMises"`, `"Stress"`, `"Strain"`, `"StressX/Y/Z"` |

`"Solution"` and `"Derivative"` belong to Poisson.

## Small queries

```cpp
// Area (2D), length (1D) or volume (3D) of a geometric element
REAL area = gel->Volume();          // there is no TPZGeoEl::Area()
REAL side = gel->SideArea(side);    // measure of one side
REAL total = gmesh->Area(EDomain);  // total measure of the elements with this id

// Integral over the domain of a post-processing variable
const std::set<int> domain = {EDomain};
TPZVec<STATE> integral = cmesh->Integrate("SigmaX", domain);   // one entry per component
// per element: TPZVec<STATE> v = cel->IntegrateSolution(varIndex);

// Value at a physical point (x always has 3 coordinates)
TPZManVector<REAL, 3> x = {xp, yp, 0.}, qsi(2, 0.);
int64_t startEl = 0;
TPZGeoEl *gel = gmesh->FindElement(x, qsi, startEl, /*targetDim=*/2);
TPZCompEl *cel = gel->Reference();
TPZManVector<STATE, 3> value(3, 0.);
cel->Solution(qsi, cel->Material()->VariableIndex("Displacement"), value);
```

**Threads.** Set them on the structural matrix with `strmat.SetNumThreads(n)` before
`an.SetStructuralMatrix(strmat)`. The VTK output takes them with `vtk.SetNThreads(n)`, and the
error computation with `an.SetThreadsForError(n)`. `TPZLinearAnalysis` has no `SetNumThreads`.
The parallel strategy is the second template argument of the structural matrix, not a separate
object: `TPZSkylineStructMatrix<STATE>` uses `TPZStructMatrixOR<STATE>` by default, and
`TPZSkylineStructMatrix<STATE, TPZStructMatrixOT<STATE>>` uses graph colouring.
`TPZStructMatrixOT` alone cannot be passed to `SetStructuralMatrix`.

The analysis also integrates a variable: `an.Integrate("SigmaX", domain)` gives the same as
`cmesh->Integrate`.
