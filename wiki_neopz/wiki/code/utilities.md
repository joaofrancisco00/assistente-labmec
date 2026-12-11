---
type: code
status: verified
updated: 2026-12-11
confidence: high
tags:
  - neopz
  - utilities
  - tpzfnmatrix
  - tpzlogger
  - tpzsimpletimer
  - tpzanalyticsolution
  - refpattern
---

# Everyday utilities in LabMeC code: TPZFNMatrix, TPZManVector, TPZLogger, TPZSimpleTimer

Small classes that appear in almost every LabMeC research code but are
rarely the subject of a question. Generated code should use them the same
way.

## TPZFNMatrix<N, T> — small matrices without heap allocation

`TPZFNMatrix<N, TVar>` (`pzfmatrix.h`) is a `TPZFMatrix<TVar>` with an
internal buffer of `N` entries; up to `N = rows × cols` it never calls
`new`. It is the type of choice for per-integration-point work inside
`Contribute`, `Errors` and `Solution` (gradients, tensors, Jacobians):

```cpp
TPZFNMatrix<9, STATE> gradu(3, 1, 0.);   // 3×1, zero-initialised, on the stack
TPZFNMatrix<3, REAL>  vi(3, 1);          // H(div) direction × scalar shape
```

- It *is* a `TPZFMatrix`: pass it anywhere a `TPZFMatrix<T>&` is expected.
- `Resize`/`Redim` beyond `N` falls back to the heap — correct, only slower.
- Single-index `operator()(i)` is not `const`; on a `const` matrix write
  `m(i, 0)` (e.g. `datavec[0].divphi(ivec, 0)`).
- The vector analogue is `TPZManVector<T, N>` (`pzmanvector.h`): a `TPZVec`
  with `N` inline slots, e.g. `TPZManVector<REAL, 3> x(3, 0.)` for a
  point. Sizing constructors: `(size)`, `(size, value)`, and initializer
  lists `= {0., 0., 0.}`.

## TPZLogger — logging that compiles away

`TPZLogger` (`pzlog.h`) wraps log4cxx and only exists when NeoPZ was built
with `-DUSING_LOG4CXX=ON`, which defines `PZ_LOG` in `pz_config.h`. The
LabMeC pattern:

```cpp
#include "pzlog.h"
#ifdef PZ_LOG
static TPZLogger logger("myapp.solver");        // one per translation unit
#endif

void Step(const TPZFMatrix<STATE> &u) {
#ifdef PZ_LOG
    if (logger.isDebugEnabled()) {               // check BEFORE building the message
        std::stringstream sout;
        u.Print("u", sout);
        LOGPZ_DEBUG(logger, sout.str());
    }
#endif
}

int main() {
#ifdef PZ_LOG
    TPZLogger::InitializePZLOG();                // default config (Util/log4cxx.cfg)
    // or TPZLogger::InitializePZLOG("my_log4cxx.cfg");
#endif
}
```

- **Without `PZ_LOG` there is no `TPZLogger` class and no `LOGPZ_DEBUG` /
  `LOGPZ_INFO` macros** (the dummy definitions in `pzlog.h` are commented
  out). Code that declares a logger or calls those macros outside
  `#ifdef PZ_LOG` does not compile on a default NeoPZ build.
- **`#include "pzlog.h"` always goes OUTSIDE the `#ifdef PZ_LOG`.** The header
  exists in every build and it is what brings `PZ_LOG` in (through
  `pz_config.h`); with the include inside the guard the macro is never
  defined and the logging never turns on.
- `LOGPZ_WARN`, `LOGPZ_ERROR` and `LOGPZ_FATAL` exist in both builds; without
  log4cxx they print the message to `std::cout`.
- The log files go to a `LOG` folder next to **the executable**.
- Always test `isDebugEnabled()` / `isInfoEnabled()` first: formatting the
  message is the expensive part.

## TPZSimpleTimer — scoped wall-clock timing

`TPZSimpleTimer` (`TPZSimpleTimer.h`) measures from construction to
destruction, in milliseconds:

```cpp
{
    TPZSimpleTimer total("Assemble+Solve");
    an.Assemble();
    std::cout << "assemble: " << total.ReturnTimeDouble() << " ms\n";
    an.Solve();
}   // destructor stops it
TPZSimpleTimer t("verbose", /*alwaysPrint=*/true);   // prints "[verbose:12.3ms]" on destruction
```

- `ReturnTimeDouble()` (ms) / `ReturnTimeString()` read the elapsed time
  without stopping.
- Timers nest: a timer created while another is alive registers as its
  child and its report is appended to the parent's
  (`[outer:…ms\n\t[inner:…ms]]`), printed when the printing timer is
  destroyed.
- For per-step timing in a convergence study see
  `flows/convergence-analytic-complete-recipe.md`.

## Related utilities with their own recipes

| utility | header | recipe |
|---|---|---|
| `TLaplaceExample1`, `TElasticity2DAnalytic`, `TStokesAnalytic` (manufactured solutions, `fExact`, `fSignConvention`, `ExactSolution()`, `ForceFunc()`) | `TPZAnalyticSolution.h` | `flows/convergence-analytic-complete-recipe.md` |
| `gRefDBase` (`TPZRefPatternDataBase`), `TPZGeoEl::Divide`, `TPZRefPatternTools`, `TPZCheckGeom::UniformRefine` | `TPZRefPatternDataBase.h`, `TPZRefPatternTools.h`, `pzcheckgeom.h` | `flows/refinement-refpattern-complete-recipe.md` |
| `TPZMatWithMem<TMem>` (data per integration point, `SetUpdateMem`) | `TPZMatWithMem.h` | `flows/time-newton-loop-complete-recipe.md` |
| `TPZMatCombinedSpacesT` (multiphysics materials, `datavec`) | `TPZMatCombinedSpaces.h` | `flows/multiphysics-material-complete-recipe.md` |
| `TPZGeoMeshBuilder` (insert nodes/elements from external data) | `TPZGeoMeshBuilder.h` | `flows/gmsh-api-complete-recipe.md` |

## Upstream pitfalls found while writing the recipes (develop, Dec 2026)

- **Newton loop diverges to nan from the second iteration** with
  `TPZSkylineNSymStructMatrix` + `ELU` (the first step is fine): the matrix
  is already decomposed. `TPZSkylNSymMatrix::Zero()` does not reset the
  factorisation flag, so the re-assembled non-symmetric skyline matrix is
  treated as LU factors.
  Call `an.MatrixSolver<STATE>().Matrix()->SetIsDecomposed(ENoDecompose)`
  after `Assemble` in Newton loops (fix:
  `patches/neopz-develop-skylnsym-zero.patch`).
- `TPZMatSingleSpaceBC` does not forward `GetSolDimensions`: a boundary
  condition cannot request `fNeedsSol`; impose nonlinear Dirichlet data on
  the Newton increment.
- With `USING_EIGEN=ON` and no MKL, `TPZSpStructMatrix` does not compile
  (`TPZEigenSparseMatrix` is symmetric); fix:
  `patches/neopz-develop-eigen-spstruct.patch`.
