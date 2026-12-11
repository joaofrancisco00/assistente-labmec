---
type: code
status: verified
updated: 2026-12-11
confidence: high
tags:
  - neopz
  - integration
  - gmsh
  - json
  - eigen3
  - metis
  - lapack
  - mumps
  - mkl
---

# External libraries used with NeoPZ (Gmsh, nlohmann::json, Eigen3, METIS, LAPACK, MKL/MUMPS)

There are two different kinds of "external library" in a NeoPZ program.
Mixing them up is the main source of wrong answers.

## 1. Packages INSIDE NeoPZ (chosen when NeoPZ is built)

METIS, LAPACK/OpenBLAS, MKL, MUMPS and OpenMP are linked into `libpz` by
NeoPZ's own CMake options. User code never includes their headers; it uses
NeoPZ classes and checks the exported macros.

| NeoPZ cmake option | macro in user code | what it enables |
|---|---|---|
| `USING_METIS=ON` | `PZ_USING_METIS` | `TPZLinearAnalysis an(cmesh, RenumType::EMetis)` |
| `USING_LAPACK=ON` | `PZ_USING_LAPACK` | `TPZLapackEigenSolver<STATE>`, `TPZKrylovEigenSolver`, `TPZEigenAnalysis`, BLAS in `TPZFMatrix::MultAdd` |
| `USING_MKL=ON` | `PZ_USING_MKL` | `TPZSSpStructMatrix` / `TPZSpStructMatrix` (Pardiso) |
| `USING_MUMPS=ON` | `PZ_USING_MUMPS` | `TPZSSpStructMatrixMumps` / `TPZSpStructMatrixMumps` |
| `USING_OMP=ON` | — | OpenMP threads in assembly |

Portable code guards every optional class **and its `#include`**:

```cpp
#ifdef PZ_USING_MKL
#include "TPZSSpStructMatrix.h"
#elif defined(PZ_USING_MUMPS)
#include "TPZSSpStructMatrixMumps.h"
#endif
...
#ifdef PZ_USING_MKL
    TPZSSpStructMatrix<STATE> strmat(cmesh);
#elif defined(PZ_USING_MUMPS)
    TPZSSpStructMatrixMumps<STATE> strmat(cmesh);
#else
    TPZSkylineStructMatrix<STATE> strmat(cmesh);
#endif
```

Full example: `flows/metis-lapack-eigen-complete-recipe.md`.

Building NeoPZ with them (Linux/macOS/MSYS2 alike):

```bash
cmake -S neopz -B build -DCMAKE_INSTALL_PREFIX=$HOME/opt/neopz-develop \
      -DUSING_LAPACK=ON -DUSING_METIS=ON -DUSING_OMP=ON   # + -DUSING_MUMPS=ON -DMUMPS_ROOT=...
cmake --build build -j4 && cmake --install build
```

`USING_MUMPS` needs a MUMPS built with CMake (it looks for
`MUMPSConfig.cmake`, e.g. the `giavancini/mumps` package); the distro
packages (`libmumps-seq-dev`, MSYS2 `mumps`) ship no CMake config.

## 2. Partner libraries used NEXT TO NeoPZ (included by the user program)

| library | include | CMake | packages (MSYS2 / apt / brew) | recipe |
|---|---|---|---|---|
| Gmsh API | `<gmsh.h>` | `find_path(GMSH_INCLUDE_DIR gmsh.h)` + `find_library(GMSH_LIBRARY gmsh)` | `mingw-w64-ucrt-x86_64-gmsh` / `libgmsh-dev` / `gmsh` | `flows/gmsh-api-complete-recipe.md` |
| nlohmann::json | `<nlohmann/json.hpp>` (or vendored `"json.hpp"`) | `find_package(nlohmann_json 3)` → `nlohmann_json::nlohmann_json` | `mingw-w64-ucrt-x86_64-nlohmann-json` / `nlohmann-json3-dev` / `nlohmann-json` | `flows/json-problem-data-complete-recipe.md` |
| Eigen3 | `<Eigen/Dense>` | `find_package(Eigen3 NO_MODULE)` → `Eigen3::Eigen` | `mingw-w64-ucrt-x86_64-eigen3` / `libeigen3-dev` / `eigen` | `flows/eigen-interop-complete-recipe.md` |
| Catch2 v3 | `<catch2/catch_test_macros.hpp>` | `find_package(Catch2 3)` → `Catch2::Catch2WithMain` | `mingw-w64-ucrt-x86_64-catch` / `catch2` / `catch2` | — |

Facts the assistant must respect:

- NeoPZ has **no wrapper classes** for these libraries: there is no
  `TPZGmshAPI`, `TPZJsonReader`, `TPZEigenMatrix`. The bridge is always a
  file (`.msh`, `.json`, `.vtk`) or raw memory (`&A(0,0)` of a `TPZFMatrix`).
- Gmsh → NeoPZ goes through `TPZGmshReader` (msh 3.x/4.x only); physical
  group names are mapped to material ids with `SetDimNamePhysical` before
  `GeometricGmshMesh`.
- `TPZFMatrix` is column-major and contiguous: `Eigen::Map<Eigen::MatrixXd>`
  over `&A(0,0)` views it without copying.
- `Eigen` (linear algebra library) is unrelated to NeoPZ's eigen*value*
  classes (`TPZEigenAnalysis`, `TPZLapackEigenSolver`).
- A JSON input is parsed once into a plain struct (`ProblemData`); NeoPZ
  code reads only the struct.

## Linking against a STATIC libpz (MSYS2 default)

A static `libpz.a` exports its dependencies as
`$<LINK_ONLY:OpenMP::OpenMP_CXX>`, METIS/OpenBLAS paths, `MUMPS::MUMPS`.
`NeoPZConfig.cmake` does not call `find_dependency`, so the consumer must:

```cmake
find_package(NeoPZ REQUIRED)
get_target_property(_pz_deps NeoPZ::pz INTERFACE_LINK_LIBRARIES)
if(_pz_deps MATCHES "OpenMP::")
    find_package(OpenMP REQUIRED)
endif()
```

## Python side

- Mesh generation: `import gmsh` (pip `gmsh`) has the same API as `<gmsh.h>`
  (`gmsh.model.occ.addRectangle`, `addPhysicalGroup`, `setPhysicalName`).
- Post-processing: `pyvista.read("<plotfile>.0.vtk")` reads the
  `TPZVTKGenerator` output; fields are in `mesh.point_data["Solution"]` etc.
