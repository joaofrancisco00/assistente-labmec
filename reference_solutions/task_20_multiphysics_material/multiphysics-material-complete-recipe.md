# Complete recipe: custom multiphysics material (TPZMatCombinedSpacesT) — mixed Poisson written by hand

How to write **your own combined-spaces (multiphysics) material**, the most
common kind of class in the LabMeC research codes (mixed Darcy, poroelastic,
Stokes, coupled flow/transport). Use this when the user asks to "write a
custom material", "implement Contribute for a mixed/multiphysics problem",
derive from `TPZMatCombinedSpacesT`, use `datavec`, or reproduce
`TPZMixedDarcyFlow` by hand, and when they ask what `datavec` is or how the H(div)
shape functions of a mixed Darcy material are built (`datavec[0].fVecShapeIndex`,
`fDeformedDirections`, `divphi`). The recipe solves
`K⁻¹ q + ∇p = 0, ∇·q = f` on the unit square and checks the result against
NeoPZ's `TPZMixedDarcyFlow` (relative difference ~1e-15).

## Step by step

1. **Base class** —
   `TPZMatBase<STATE, TPZMatCombinedSpacesT<STATE>, TPZMatErrorCombinedSpaces<STATE>>`.
   `TPZMatBase` adds forcing function / exact solution / `CreateBC`;
   `TPZMatCombinedSpacesT` gives the `datavec` interface;
   `TPZMatErrorCombinedSpaces` adds error evaluation. Override `Name`,
   `Dimension`, `NStateVariables` and `NewMaterial` (a copy).
2. **One `TPZMaterialDataT` per atomic space** — `datavec[i]` follows the
   order of the atomic meshes in the `TPZMultiphysicsCompMesh`. With
   `TPZHDivApproxCreator` (Darcy) it is `datavec[0]` = flux H(div),
   `datavec[1]` = pressure L2.
3. **H(div) functions** — function `iq` is the scalar `phi(ishape)` times the
   direction `fDeformedDirections(:, ivec)`, with
   `(ivec, ishape) = fVecShapeIndex[iq]`; its divergence is
   `divphi(ivec, 0)`. The number of flux functions is
   `fVecShapeIndex.size()`, **not** `phi.Rows()`.
4. **Block layout of `ek`/`ef`** — rows/columns of `datavec[0]` first, then
   `datavec[1]` shifted by `nq`: `[A Bᵀ; B 0]`, with
   `A = (K⁻¹ q, v)`, `B = -(∇·q, w)`, load `-(f, w)` (the sign convention of
   `TPZMixedDarcyFlow`).
5. **`ContributeBC`** — on a boundary element only the flux space is
   active: `datavec[0].phi` holds the normal-flux functions. Type 0 =
   imposed pressure, a *natural* term `-(p_D, v·n)`; type 1 = imposed normal
   flux, an *essential* condition imposed by penalty (`fBigNumber`).
6. **Data requirements** — `FillDataRequirements` /
   `FillBoundaryConditionDataRequirements` tell the elements what to compute
   (`fNeedsNormal` on the boundary). Both are pure virtual in the
   combined-spaces interface.
7. **Post-processing** — `VariableIndex` / `NSolutionVariables` /
   `Solution(datavec, var, sol)` give names for `TPZVTKGenerator`.
   `datavec[0].sol[0]` is the flux vector, `datavec[0].divsol[0][0]` its
   divergence, `datavec[1].sol[0][0]` the pressure.
8. **Errors** — `NEvalErrors()` and `Errors(datavec, errors)` return
   **squared** values per integration point; `PostProcessError` integrates
   and takes the square root. Return at least 3 norms (the analysis
   printout expects that), and pass `PostProcessError` a vector
   **pre-sized** to `NEvalErrors()`.
9. **Meshes** — the same `TPZHDivApproxCreator` builds the atomic +
   multiphysics meshes for any material: `InsertMaterialObject(mat)` and
   `InsertMaterialObject(mat->CreateBC(...))`.
10. **Solver** — the system is a saddle point: `ELDLt` (or a sparse
    symmetric indefinite solver), never `ECholesky`.

## Complete code (compilable)

```cpp
// multiphysics_material.cpp — Reference solution: a custom MULTIPHYSICS
// material (combined spaces) — mixed Poisson/Darcy written by hand and
// checked against NeoPZ's TPZMixedDarcyFlow
//
//   K⁻¹ q + ∇p = 0,   ∇·q = f   in [0,1]²,   p = 0 on the boundary
//
// A combined-spaces material receives ONE TPZMaterialDataT per atomic space
// (datavec[0] = flux H(div), datavec[1] = pressure L2) and fills the element
// matrix block by block: [A Bᵀ; B 0]. It derives from
//   TPZMatBase<STATE, TPZMatCombinedSpacesT<STATE>, TPZMatErrorCombinedSpaces<STATE>>
// — the most common kind of custom material in the LabMeC research codes.

#include "pzgmesh.h"                      // TPZGeoMesh
#include "TPZGeoMeshTools.h"              // TPZGeoMeshTools::CreateGeoMeshOnGrid
#include "MMeshType.h"                    // MMeshType::EQuadrilateral
#include "pzcmesh.h"                      // TPZCompMesh
#include "TPZMultiphysicsCompMesh.h"      // TPZMultiphysicsCompMesh
#include "TPZHDivApproxCreator.h"         // TPZHDivApproxCreator
#include "TPZEnumApproxFamily.h"          // HDivFamily::EHDivStandard
#include "TPZMatBase.h"                   // TPZMatBase
#include "TPZMatCombinedSpaces.h"         // TPZMatCombinedSpacesT
#include "TPZMatErrorCombinedSpaces.h"    // TPZMatErrorCombinedSpaces
#include "TPZMaterialDataT.h"             // TPZMaterialDataT
#include "TPZBndCondT.h"                  // TPZBndCondT
#include "DarcyFlow/TPZMixedDarcyFlow.h"  // reference material for the check
#include "TPZLinearAnalysis.h"            // TPZLinearAnalysis
#include "pzskylstrmatrix.h"              // TPZSkylineStructMatrix
#include "pzstepsolver.h"                 // TPZStepSolver
#include "pzfmatrix.h"                    // TPZFMatrix, TPZFNMatrix
#include "pzmanvector.h"                  // TPZManVector
#include "TPZVTKGenerator.h"              // TPZVTKGenerator
#include <cmath>
#include <iostream>
#include <sstream>
#include <string>

enum EMatid { ENone, EDomain, EBC };

// ── The custom combined-spaces material ──────────────────────────────────
class TPZMyMixedPoisson
    : public TPZMatBase<STATE, TPZMatCombinedSpacesT<STATE>, TPZMatErrorCombinedSpaces<STATE>> {
    using TBase = TPZMatBase<STATE, TPZMatCombinedSpacesT<STATE>, TPZMatErrorCombinedSpaces<STATE>>;
    int fDim{2};
    STATE fK{1.};   // constant permeability

public:
    TPZMyMixedPoisson(int id, int dim, STATE K) : TBase(id), fDim(dim), fK(K) {}

    std::string Name() const override { return "TPZMyMixedPoisson"; }
    int Dimension() const override { return fDim; }
    int NStateVariables() const override { return 1; }
    TPZMaterial *NewMaterial() const override { return new TPZMyMixedPoisson(*this); }

    // datavec[0] = flux (H(div)), datavec[1] = pressure (L2)
    void Contribute(const TPZVec<TPZMaterialDataT<STATE>> &datavec, REAL weight,
                    TPZFMatrix<STATE> &ek, TPZFMatrix<STATE> &ef) override {
        const TPZMaterialDataT<STATE> &dq = datavec[0];
        const TPZMaterialDataT<STATE> &dp = datavec[1];
        const TPZFMatrix<REAL> &phiQ = dq.phi;      // scalar part of the H(div) functions
        const TPZFMatrix<REAL> &phiP = dp.phi;      // pressure functions
        const int nq = dq.fVecShapeIndex.size();    // number of flux functions
        const int np = phiP.Rows();
        STATE f = 0.;
        if (fForcingFunction) {
            TPZManVector<STATE, 1> res(1);
            fForcingFunction(dp.x, res);
            f = res[0];
        }
        // H(div) function iq = scalar phiQ(ishape) × direction fDeformedDirections(:, ivec)
        for (int iq = 0; iq < nq; iq++) {
            const int ivec = dq.fVecShapeIndex[iq].first;
            const int ishape = dq.fVecShapeIndex[iq].second;
            TPZFNMatrix<3, REAL> vi(3, 1);           // small fixed-size buffer (no heap)
            for (int d = 0; d < 3; d++) vi(d, 0) = phiQ(ishape, 0) * dq.fDeformedDirections(d, ivec);
            // A block: (K⁻¹ q, v)
            for (int jq = 0; jq < nq; jq++) {
                const int jvec = dq.fVecShapeIndex[jq].first;
                const int jshape = dq.fVecShapeIndex[jq].second;
                REAL dot = 0.;
                for (int d = 0; d < 3; d++)
                    dot += vi(d, 0) * phiQ(jshape, 0) * dq.fDeformedDirections(d, jvec);
                ek(iq, jq) += weight * dot / fK;
            }
            // B and Bᵀ blocks: -(p, ∇·v) and -(∇·q, w)
            const REAL divi = dq.divphi(ivec, 0);
            for (int jp = 0; jp < np; jp++) {
                const REAL b = -weight * divi * phiP(jp, 0);
                ek(iq, nq + jp) += b;
                ek(nq + jp, iq) += b;
            }
        }
        // load: -(f, w) on the pressure rows (same sign convention as TPZMixedDarcyFlow)
        for (int ip = 0; ip < np; ip++) ef(nq + ip, 0) += -weight * f * phiP(ip, 0);
    }

    // On a boundary element only the flux space is active: datavec[0]
    void ContributeBC(const TPZVec<TPZMaterialDataT<STATE>> &datavec, REAL weight,
                      TPZFMatrix<STATE> &ek, TPZFMatrix<STATE> &ef,
                      TPZBndCondT<STATE> &bc) override {
        const TPZFMatrix<REAL> &phiQ = datavec[0].phi;   // normal flux functions
        const int nq = phiQ.Rows();
        const STATE v2 = bc.Val2()[0];
        if (bc.Type() == 0) {            // Dirichlet: imposed PRESSURE, natural term
            for (int iq = 0; iq < nq; iq++) ef(iq, 0) += -weight * v2 * phiQ(iq, 0);
        } else if (bc.Type() == 1) {     // Neumann: imposed normal FLUX, by penalty
            for (int iq = 0; iq < nq; iq++) {
                ef(iq, 0) += TPZMaterial::fBigNumber * v2 * phiQ(iq, 0) * weight;
                for (int jq = 0; jq < nq; jq++)
                    ek(iq, jq) += TPZMaterial::fBigNumber * phiQ(iq, 0) * phiQ(jq, 0) * weight;
            }
        }
    }

    // What the element must compute for each space (normals on the boundary)
    void FillDataRequirements(TPZVec<TPZMaterialDataT<STATE>> &datavec) const override {
        for (auto &d : datavec) d.SetAllRequirements(false);
    }
    void FillBoundaryConditionDataRequirements(int type, TPZVec<TPZMaterialDataT<STATE>> &datavec) const override {
        for (auto &d : datavec) d.SetAllRequirements(false);
        datavec[0].fNeedsNormal = true;
    }

    // Post-processing names for TPZVTKGenerator
    int VariableIndex(const std::string &name) const override {
        if (name == "Flux") return 1;
        if (name == "Pressure") return 2;
        return TBase::VariableIndex(name);
    }
    int NSolutionVariables(int var) const override {
        if (var == 1) return 3;
        if (var == 2) return 1;
        return TBase::NSolutionVariables(var);
    }
    void Solution(const TPZVec<TPZMaterialDataT<STATE>> &datavec, int var, TPZVec<STATE> &sol) override {
        sol.Resize(NSolutionVariables(var));
        if (var == 1) {
            for (int d = 0; d < 3; d++) sol[d] = d < fDim ? datavec[0].sol[0][d] : 0.;
        } else if (var == 2) {
            sol[0] = datavec[1].sol[0][0];
        }
    }

    // TPZMatErrorCombinedSpaces: squared errors per integration point
    // (PostProcessError integrates and takes the square root):
    // [0] pressure L2, [1] flux L2, [2] divergence L2 — 3 norms, as the
    // TPZAnalysis error printout expects
    int NEvalErrors() const override { return 3; }
    void Errors(const TPZVec<TPZMaterialDataT<STATE>> &datavec, TPZVec<REAL> &errors) override {
        errors.Resize(NEvalErrors());
        errors.Fill(0.);
        TPZManVector<STATE, 1> u(1);
        TPZFNMatrix<3, STATE> gradu(3, 1, 0.);
        fExactSol(datavec[1].x, u, gradu);
        const STATE dp = datavec[1].sol[0][0] - u[0];
        errors[0] = dp * dp;
        for (int d = 0; d < fDim; d++) {
            const STATE dq = datavec[0].sol[0][d] - (-fK * gradu(d, 0));   // q = -K ∇u
            errors[1] += dq * dq;
        }
        TPZManVector<STATE, 1> f(1, 0.);
        if (fForcingFunction) fForcingFunction(datavec[1].x, f);       // ∇·q = f
        const STATE ddiv = datavec[0].divsol[0][0] - f[0];
        errors[2] = ddiv * ddiv;
    }
};

// ── Mixed meshes built by TPZHDivApproxCreator, for any material ─────────
TPZMultiphysicsCompMesh *CreateMixedMesh(TPZGeoMesh *gmesh, TPZMaterialT<STATE> *mat) {
    TPZHDivApproxCreator creator(gmesh);
    creator.SetProbType(ProblemType::EDarcy);
    creator.HdivFamily() = HDivFamily::EHDivStandard;
    creator.SetDefaultOrder(1);
    creator.SetShouldCondense(false);
    mat->SetForcingFunction([](const TPZVec<REAL> &x, TPZVec<STATE> &f) {
        f[0] = 2. * M_PI * M_PI * std::sin(M_PI * x[0]) * std::sin(M_PI * x[1]);
    }, 4);
    creator.InsertMaterialObject(mat);
    TPZFMatrix<STATE> val1(1, 1, 0.);
    TPZManVector<STATE, 1> val2 = {0.};
    creator.InsertMaterialObject(mat->CreateBC(mat, EBC, 0, val1, val2));
    return creator.CreateApproximationSpace();
}

TPZFMatrix<STATE> Solve(TPZMultiphysicsCompMesh *cmesh) {
    TPZLinearAnalysis an(cmesh, RenumType::ENone);   // same numbering in both runs
    TPZSkylineStructMatrix<STATE> strmat(cmesh);
    an.SetStructuralMatrix(strmat);
    TPZStepSolver<STATE> solver;
    solver.SetDirect(ELDLt);                         // saddle point: ELDLt, never ECholesky
    an.SetSolver(solver);
    an.Assemble();
    an.Solve();
    return cmesh->Solution();
}

void DeleteMixed(TPZMultiphysicsCompMesh *cmesh) {
    const TPZVec<TPZCompMesh *> atomics = cmesh->MeshVector();
    delete cmesh;
    for (auto *m : atomics) delete m;
}

int main() {
    const TPZManVector<REAL, 3> minX = {0., 0., 0.};
    const TPZManVector<REAL, 3> maxX = {1., 1., 0.};
    const TPZManVector<int, 2> nDivs = {6, 6};
    const TPZManVector<int, 5> matIds = {EDomain, EBC, EBC, EBC, EBC};
    TPZGeoMesh *gmesh = TPZGeoMeshTools::CreateGeoMeshOnGrid(
        2, minX, maxX, matIds, nDivs, MMeshType::EQuadrilateral, true);

    // 1) our material
    auto *mine = new TPZMyMixedPoisson(EDomain, 2, 1.);
    mine->SetExactSol([](const TPZVec<REAL> &x, TPZVec<STATE> &u, TPZFMatrix<STATE> &du) {
        u[0] = std::sin(M_PI * x[0]) * std::sin(M_PI * x[1]);
        du(0, 0) = M_PI * std::cos(M_PI * x[0]) * std::sin(M_PI * x[1]);
        du(1, 0) = M_PI * std::sin(M_PI * x[0]) * std::cos(M_PI * x[1]);
    }, 4);
    TPZMultiphysicsCompMesh *cmine = CreateMixedMesh(gmesh, mine);
    const TPZFMatrix<STATE> solMine = Solve(cmine);

    TPZLinearAnalysis anErr(cmine, RenumType::ENone);
    anErr.SetExact(mine->ExactSol(), 4);
    TPZManVector<REAL, 3> err(mine->NEvalErrors(), 0.);   // PRE-SIZED to NEvalErrors()
    std::stringstream errLog;                         // PostProcessError prints a report
    anErr.PostProcessError(err, false, errLog);
    TPZVec<std::string> fields = {"Pressure", "Flux"};
    auto vtk = TPZVTKGenerator(cmine, fields, "multiphysics_material", 1);
    vtk.Do();

    // 2) NeoPZ's TPZMixedDarcyFlow on identical meshes
    auto *ref = new TPZMixedDarcyFlow(EDomain, 2);
    ref->SetConstantPermeability(1.);
    TPZMultiphysicsCompMesh *cref = CreateMixedMesh(gmesh, ref);
    const TPZFMatrix<STATE> solRef = Solve(cref);

    TPZFMatrix<STATE> diff = solMine - solRef;
    const REAL rel = Norm(diff) / Norm(solRef);
    std::cout << "NEquations: " << cmine->NEquations() << '\n'
              << "L2 errors: pressure " << err[0] << ", flux " << err[1]
              << ", div " << err[2] << '\n'
              << "relative difference to TPZMixedDarcyFlow: " << rel << '\n';

    DeleteMixed(cmine);
    DeleteMixed(cref);
    delete gmesh;
    return rel < 1.e-10 ? 0 : 1;
}
```

## Common mistakes

- **Counting flux functions with `datavec[0].phi.Rows()`** — that is the
  number of *scalar* shape functions; H(div) functions are
  `fVecShapeIndex.size()` combinations of scalar × direction.
- **`divphi(ivec)` on a `const TPZFNMatrix`** — `operator()(i)` is not
  const; write `divphi(ivec, 0)`.
- **Indexing the pressure block from 0** — the pressure rows start at
  `nq`, the size of the first space.
- **Using `datavec[1]` in `ContributeBC`** — on the boundary only the flux
  space has functions.
- **`TPZManVector<REAL> err;` passed empty to `PostProcessError`** — stops
  with `nerrors 1 true_error.NElements 0`; size it with `NEvalErrors()`.
- **`NEvalErrors() < 3`** — `TPZAnalysis` prints "At least 3 norms are
  expected" and stops.
- **Forgetting `NewMaterial`** — `TPZCompMesh` clones materials; without the
  override the copy is the base class.
- **`ECholesky` on the mixed system** — the matrix is indefinite.
