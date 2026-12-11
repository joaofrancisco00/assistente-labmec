# Complete recipe: manual time loop + Newton loop (nonlinear transient problem with material memory)

How to write the **time-stepping and Newton–Raphson loops by hand**, as the
LabMeC research codes do (they rarely use a ready-made nonlinear driver).
Use this when the user asks for a transient/time-dependent problem,
implicit Euler, a nonlinear material, "Newton loop", "residual and
Jacobian/tangent", "store the previous time step", `TPZMatWithMem`,
`SetUpdateMem`, or one VTK file per time step — and when a Newton loop on
`TPZSkylineNSymStructMatrix` + `ELU` diverges to `nan` from the second iteration
(the re-assembled matrix keeps the LU flag; see the common mistakes). The recipe solves
`∂u/∂t − ∇·((1+u²)∇u) = f` with the manufactured solution
`u = t·sin(πx)sin(πy)` (backward Euler is exact for it, so the final error is
purely spatial) and shows quadratic convergence (4 iterations per step).

## Step by step

1. **Material with memory** —
   `TPZMatBase<STATE, TPZMatSingleSpaceT<STATE>, TPZMatWithMem<TMem>, TPZMatErrorSingleSpace<STATE>>`.
   `TMem` is a small `TPZSavable` struct holding the previous time level
   `uⁿ` (it needs `ClassId`, `Write`, `Read`, `Print` and `operator<<`).
   `SetDefaultMem(initial)` *before* `AutoBuild` gives the initial condition.
2. **Mesh with memory** — `cmesh->SetAllCreateFunctionsContinuousWithMem()`
   instead of `SetAllCreateFunctionsContinuous()`: the elements allocate one
   memory item per integration point and pass its index in
   `data.intGlobPtIndex` → `this->MemItem(data.intGlobPtIndex)`.
3. **Nonlinear data** — override `FillDataRequirements` with
   `data.fNeedsSol = true` **and** `GetSolDimensions(u_len, du_row, du_col)`;
   without them `data.sol`/`data.dsol` are empty (segfault) or NeoPZ stops
   with "GetSolDimensions and Solution methods should be implemented".
4. **Newton convention in `Contribute`** — `ek` = Jacobian at the current
   solution, `ef` = **minus** the residual. Here
   `R = ((u−uⁿ)/dt, v) + ((1+u²)∇u, ∇v) − (f, v)` and
   `J = (φ/dt, v) + ((1+u²)∇φ, ∇v) + (2u φ ∇u, ∇v)`. `data.dsol[0]` and
   `data.dphix` are in the same element axes, so their dot product is the
   physical one.
5. **Dirichlet on the increment** — start from a guess that satisfies
   `u = g` and put only the penalty in `ek` (`ef` untouched), so Newton keeps
   `δu = 0` on the boundary. The BC material cannot read `data.sol`:
   `TPZMatSingleSpaceBC` does not forward `GetSolDimensions`.
6. **Analysis created once** — `TPZLinearAnalysis` + a **non-symmetric**
   matrix (`TPZSkylineNSymStructMatrix` + `ELU`; the `k'(u)` term breaks
   symmetry, and the symmetric skyline has no `ELU`).
7. **Newton loop** — `an.Assemble()`; reset the factorisation flag
   (`an.MatrixSolver<STATE>().Matrix()->SetIsDecomposed(ENoDecompose)`, see
   the mistakes); `an.Solve()` → `an.Solution()` is the **increment** δu;
   `u += δu; an.LoadSolution(u)` so the next `Assemble` sees `uᵏ⁺¹`. Stop on
   the relative correction `|δu| ≤ tol·(1+|u|)`.
8. **Time loop** — set the time in the material/forcing function, run the
   Newton loop, then copy the converged `u` into the memory:
   `mat->SetUpdateMem(true); an.AssembleResidual(); mat->SetUpdateMem(false);`
   (`Contribute` writes `MemItem(...).fUn = u` and returns when
   `GetUpdateMem()` is true).
9. **Output per step** — one `TPZVTKGenerator` created before the loop;
   `vtk.SetStep(step); vtk.Do();` writes `name.<step>.vtk`.
10. **Check** — `SetExact` + `PostProcessError` at the final time.

## Complete code (compilable)

```cpp
// time_newton_loop.cpp — Reference solution: MANUAL time loop + Newton loop
// for a nonlinear transient problem, the way the LabMeC research codes do it
//
//   ∂u/∂t − ∇·((1+u²)∇u) = f   in [0,1]²,  u = 0 on the boundary,  u(0) = 0
//
// implicit (backward) Euler in time, Newton–Raphson in each step. The
// previous time level uⁿ lives in the MATERIAL MEMORY (TPZMatWithMem): one
// item per integration point, written once a step has converged.
// Manufactured solution u = t·sin(πx)sin(πy): linear in t, so backward
// Euler is exact in time and the final error is purely spatial.

#include "pzgmesh.h"                     // TPZGeoMesh
#include "TPZGeoMeshTools.h"             // TPZGeoMeshTools::CreateGeoMeshOnGrid
#include "MMeshType.h"                   // MMeshType::EQuadrilateral
#include "pzcmesh.h"                     // TPZCompMesh
#include "TPZMatBase.h"                  // TPZMatBase
#include "TPZMatSingleSpace.h"           // TPZMatSingleSpaceT
#include "TPZMatWithMem.h"               // TPZMatWithMem
#include "TPZMatErrorSingleSpace.h"      // TPZMatErrorSingleSpace
#include "TPZMaterialDataT.h"            // TPZMaterialDataT
#include "TPZBndCondT.h"                 // TPZBndCondT
#include "TPZStream.h"                   // TPZStream (memory Write/Read)
#include "pzaxestools.h"                 // TPZAxesTools::Axes2XYZ
#include "TPZLinearAnalysis.h"           // TPZLinearAnalysis
#include "TPZSkylineNSymStructMatrix.h"  // TPZSkylineNSymStructMatrix (non-symmetric skyline)
#include "pzstepsolver.h"                // TPZStepSolver
#include "pzfmatrix.h"                   // TPZFMatrix, TPZFNMatrix
#include "pzmanvector.h"                 // TPZManVector
#include "TPZVTKGenerator.h"             // TPZVTKGenerator
#include <cmath>
#include <iostream>
#include <sstream>
#include <string>

enum EMatid { ENone, EDomain, EBC };

// ── Memory stored at each integration point ──────────────────────────────
struct TPZHeatMem : public TPZSavable {
    STATE fUn{0.};   // u at the previous time level (default = initial condition)

    int ClassId() const override { return Hash("TPZHeatMem"); }
    void Write(TPZStream &buf, int withclassid) const override { buf.Write(&fUn); }
    void Read(TPZStream &buf, void *context) override { buf.Read(&fUn); }
    void Print(std::ostream &out) const { out << "un = " << fUn << '\n'; }
};
inline std::ostream &operator<<(std::ostream &out, const TPZHeatMem &m) { m.Print(out); return out; }

// ── Nonlinear transient material ─────────────────────────────────────────
class TPZNonlinearHeat
    : public TPZMatBase<STATE, TPZMatSingleSpaceT<STATE>, TPZMatWithMem<TPZHeatMem>,
                        TPZMatErrorSingleSpace<STATE>> {
    using TBase = TPZMatBase<STATE, TPZMatSingleSpaceT<STATE>, TPZMatWithMem<TPZHeatMem>,
                             TPZMatErrorSingleSpace<STATE>>;
    int fDim{2};
    REAL fDt{1.};     // time step
    REAL fTime{0.};   // time level n+1 being solved

public:
    TPZNonlinearHeat(int id, int dim) : TBase(id), fDim(dim) {}
    std::string Name() const override { return "TPZNonlinearHeat"; }
    int Dimension() const override { return fDim; }
    int NStateVariables() const override { return 1; }
    TPZMaterial *NewMaterial() const override { return new TPZNonlinearHeat(*this); }

    void SetTimeStep(REAL dt) { fDt = dt; }
    void SetTime(REAL t) { fTime = t; }

    // Newton convention: ek = Jacobian J(uᵏ), ef = −R(uᵏ); the solver returns
    // δu with J δu = −R, then uᵏ⁺¹ = uᵏ + δu (done in main)
    void Contribute(const TPZMaterialDataT<STATE> &data, REAL weight,
                    TPZFMatrix<STATE> &ek, TPZFMatrix<STATE> &ef) override {
        TPZHeatMem &mem = this->MemItem(data.intGlobPtIndex);
        const STATE u = data.sol[0][0];
        if (this->GetUpdateMem()) {     // step converged: uⁿ ← u
            mem.fUn = u;
            return;
        }
        const TPZFMatrix<REAL> &phi = data.phi;
        const TPZFMatrix<REAL> &dphi = data.dphix;   // gradients in the element axes
        const TPZFMatrix<STATE> &du = data.dsol[0];  // ∇u in the same axes
        const int nphi = phi.Rows();
        STATE f = 0.;
        if (fForcingFunction) {
            TPZManVector<STATE, 1> res(1);
            fForcingFunction(data.x, res);
            f = res[0];
        }
        const STATE k = 1. + u * u;          // conductivity k(u)
        const STATE dk = 2. * u;             // k'(u)
        for (int i = 0; i < nphi; i++) {
            STATE gradu_gradvi = 0.;
            for (int d = 0; d < fDim; d++) gradu_gradvi += du(d, 0) * dphi(d, i);
            // residual R_i = ((u−uⁿ)/dt, v) + (k(u)∇u, ∇v) − (f, v)
            ef(i, 0) += -weight * ((u - mem.fUn) / fDt * phi(i, 0) + k * gradu_gradvi - f * phi(i, 0));
            for (int j = 0; j < nphi; j++) {
                STATE gradvj_gradvi = 0.;
                for (int d = 0; d < fDim; d++) gradvj_gradvi += dphi(d, j) * dphi(d, i);
                // J_ij = (φj/dt, φi) + (k ∇φj, ∇φi) + (k' φj ∇u, ∇φi)
                ek(i, j) += weight * (phi(j, 0) * phi(i, 0) / fDt + k * gradvj_gradvi
                                      + dk * phi(j, 0) * gradu_gradvi);
            }
        }
    }

    // Dirichlet by penalty on the INCREMENT: the initial guess already
    // satisfies u = g, so Newton must keep δu = 0 on the boundary
    // (ek gets the penalty, ef nothing). The BC material cannot read
    // data.sol: TPZMatSingleSpaceBC does not forward GetSolDimensions.
    void ContributeBC(const TPZMaterialDataT<STATE> &data, REAL weight,
                      TPZFMatrix<STATE> &ek, TPZFMatrix<STATE> &ef,
                      TPZBndCondT<STATE> &bc) override {
        if (this->GetUpdateMem()) return;
        const TPZFMatrix<REAL> &phi = data.phi;
        const REAL big = TPZMaterial::fBigNumber;
        for (int i = 0; i < phi.Rows(); i++)
            for (int j = 0; j < phi.Rows(); j++) ek(i, j) += weight * big * phi(i, 0) * phi(j, 0);
    }

    // NONLINEAR: the element must evaluate u and ∇u at each point
    // (the default requirements leave data.sol / data.dsol empty), and
    // GetSolDimensions says how big they are
    void GetSolDimensions(uint64_t &u_len, uint64_t &du_row, uint64_t &du_col) const override {
        u_len = 1;
        du_row = fDim;
        du_col = 1;
    }
    void FillDataRequirements(TPZMaterialData &data) const override {
        data.SetAllRequirements(false);
        data.fNeedsSol = true;
    }
    void FillBoundaryConditionDataRequirements(int type, TPZMaterialData &data) const override {
        data.SetAllRequirements(false);   // no fNeedsSol here (see ContributeBC)
    }

    int VariableIndex(const std::string &name) const override {
        return name == "Solution" ? 1 : TBase::VariableIndex(name);
    }
    int NSolutionVariables(int var) const override {
        return var == 1 ? 1 : TBase::NSolutionVariables(var);
    }
    void Solution(const TPZMaterialDataT<STATE> &data, int var, TPZVec<STATE> &sol) override {
        sol.Resize(1);
        sol[0] = data.sol[0][0];
    }

    // squared errors per point: [0] L2, [1] H1 semi-norm, [2] H1
    int NEvalErrors() const override { return 3; }
    void Errors(const TPZMaterialDataT<STATE> &data, TPZVec<REAL> &errors) override {
        errors.Resize(3);
        errors.Fill(0.);
        TPZManVector<STATE, 1> u(1);
        TPZFNMatrix<3, STATE> gradu(3, 1, 0.);
        fExactSol(data.x, u, gradu);
        const STATE e = data.sol[0][0] - u[0];
        errors[0] = e * e;
        TPZFNMatrix<3, STATE> dsolx(3, 1, 0.);     // ∇u_h in x, y, z
        TPZAxesTools<STATE>::Axes2XYZ(data.dsol[0], dsolx, data.axes);
        for (int d = 0; d < fDim; d++) errors[1] += (dsolx(d, 0) - gradu(d, 0)) * (dsolx(d, 0) - gradu(d, 0));
        errors[2] = errors[0] + errors[1];
    }
};

// manufactured solution u = t sin(πx) sin(πy)
static REAL gTime = 0.;
void Exact(const TPZVec<REAL> &x, TPZVec<STATE> &u, TPZFMatrix<STATE> &du) {
    const REAL sx = std::sin(M_PI * x[0]), sy = std::sin(M_PI * x[1]);
    const REAL cx = std::cos(M_PI * x[0]), cy = std::cos(M_PI * x[1]);
    u[0] = gTime * sx * sy;
    du(0, 0) = gTime * M_PI * cx * sy;
    du(1, 0) = gTime * M_PI * sx * cy;
}
void Source(const TPZVec<REAL> &x, TPZVec<STATE> &f) {
    const REAL sx = std::sin(M_PI * x[0]), sy = std::sin(M_PI * x[1]);
    const REAL cx = std::cos(M_PI * x[0]), cy = std::cos(M_PI * x[1]);
    const REAL u = gTime * sx * sy;
    const REAL grad2 = gTime * gTime * M_PI * M_PI * (cx * cx * sy * sy + sx * sx * cy * cy);
    // f = u_t − [(1+u²) Δu + 2u |∇u|²],  Δu = −2π² u
    f[0] = sx * sy - ((1. + u * u) * (-2. * M_PI * M_PI * u) + 2. * u * grad2);
}

int main() {
    const TPZManVector<REAL, 3> minX = {0., 0., 0.};
    const TPZManVector<REAL, 3> maxX = {1., 1., 0.};
    const TPZManVector<int, 2> nDivs = {8, 8};
    const TPZManVector<int, 5> matIds = {EDomain, EBC, EBC, EBC, EBC};
    TPZGeoMesh *gmesh = TPZGeoMeshTools::CreateGeoMeshOnGrid(
        2, minX, maxX, matIds, nDivs, MMeshType::EQuadrilateral, true);

    const REAL dt = 0.1, tFinal = 1.0;
    const int nSteps = static_cast<int>(std::round(tFinal / dt));
    const int maxIt = 10;
    const REAL tol = 1.e-9;    // RELATIVE, on the Newton correction |δu| / (1+|u|)

    // 1) mesh with MEMORY: the WithMem create functions allocate one memory
    //    item per integration point (index in data.intGlobPtIndex)
    TPZCompMesh *cmesh = new TPZCompMesh(gmesh);
    cmesh->SetDefaultOrder(2);
    cmesh->SetDimModel(2);
    cmesh->SetAllCreateFunctionsContinuousWithMem();
    auto *mat = new TPZNonlinearHeat(EDomain, 2);   // the mesh owns it; we keep the pointer
    mat->SetTimeStep(dt);
    mat->SetForcingFunction(Source, 4);
    mat->SetExactSol(Exact, 4);
    TPZHeatMem initial;                              // u(0) = 0
    mat->SetDefaultMem(initial);
    cmesh->InsertMaterialObject(mat);
    TPZFMatrix<STATE> val1(1, 1, 0.);
    TPZManVector<STATE, 1> val2 = {0.};
    cmesh->InsertMaterialObject(mat->CreateBC(mat, EBC, 0, val1, val2));
    cmesh->AutoBuild();

    // 2) analysis created ONCE; the matrix is re-assembled at every Newton
    //    iteration (TPZFMatrix sizes stay the same)
    TPZLinearAnalysis an(cmesh, RenumType::EDefault);
    TPZSkylineNSymStructMatrix<STATE> strmat(cmesh);   // symmetric skyline cannot do ELU
    an.SetStructuralMatrix(strmat);
    TPZStepSolver<STATE> solver;
    solver.SetDirect(ELU);           // the Jacobian is NOT symmetric (k'(u) term)
    an.SetSolver(solver);

    TPZFMatrix<STATE> u(cmesh->NEquations(), 1, 0.);   // initial guess = u(0)
    an.LoadSolution(u);
    TPZVec<std::string> fields = {"Solution"};
    auto vtk = TPZVTKGenerator(cmesh, fields, "time_newton_loop", 1);

    bool ok = true;
    for (int step = 1; step <= nSteps; step++) {      // ── time loop ──
        gTime = step * dt;
        mat->SetTime(gTime);
        int it = 0;
        REAL corr = 1.;
        std::stringstream hist;
        while (it < maxIt && corr > tol * (1. + Norm(u))) {               // ── Newton loop ──
            an.Assemble();                               // J(uᵏ) and −R(uᵏ) at the current solution
            // Re-assembling reuses the matrix of the previous iteration, already
            // LU-factorised in place. TPZSkylNSymMatrix::Zero() does not clear
            // that flag (TPZFMatrix and TPZSkylMatrix do), so the solver would
            // treat the new matrix as factors: clear it explicitly.
            an.MatrixSolver<STATE>().Matrix()->SetIsDecomposed(ENoDecompose);
            an.Solve();                                  // δu: an.Solution() holds the INCREMENT
            TPZFMatrix<STATE> &delta = an.Solution();
            corr = Norm(delta);
            u += delta;
            an.LoadSolution(u);                          // the material now sees uᵏ⁺¹
            hist << ' ' << corr;
            it++;
        }
        // stop on the RELATIVE correction: Norm(an.Rhs()) never goes to zero
        // here, because the Dirichlet rows keep the volume residual (the
        // penalty only forces δu = 0 there), and the penalty round-off
        // leaves |δu| at ~1e-10 — an absolute 1e-12 would never be met
        if (corr > tol * (1. + Norm(u))) { ok = false; std::cout << "Newton did not converge at step " << step << '\n'; }
        std::cout << "step " << step << "  t=" << gTime << "  Newton its=" << it
                  << "  |du|:" << hist.str() << '\n';
        // converged: copy u into the memory (uⁿ ← u) with one pass of Contribute
        mat->SetUpdateMem(true);
        an.AssembleResidual();
        mat->SetUpdateMem(false);
        vtk.SetStep(step);                               // one .vtk file per step
        vtk.Do();
    }

    an.SetExact(Exact, 4);
    TPZManVector<REAL, 3> err(3, 0.);
    std::stringstream errLog;
    an.PostProcessError(err, false, errLog);
    std::cout << "NEquations: " << cmesh->NEquations() << '\n'
              << "errors at t=" << gTime << ": L2 " << err[0] << ", H1 semi " << err[1] << '\n';

    delete cmesh;
    delete gmesh;
    return (ok && err[0] < 1.e-3) ? 0 : 1;
}
```

## Common mistakes

- **Re-assembling a `TPZSkylNSymMatrix` without resetting the factorisation
  flag** — `TPZLinearAnalysis::Assemble` reuses the matrix and calls
  `Zero()`, which for the non-symmetric skyline does not clear
  `fDecomposed` (upstream bug, fixed by
  `patches/neopz-develop-skylnsym-zero.patch`); the solver then treats the
  new matrix as LU factors and Newton blows up (`1e133`, `nan`). Call
  `SetIsDecomposed(ENoDecompose)` after each `Assemble`.
- **Adding `an.Solution()` to nothing** — after `Solve` it holds δu, not u;
  keep `u` yourself and call `LoadSolution(u)`.
- **Stopping on `Norm(an.Rhs())`** — with Dirichlet by penalty on the
  increment the boundary rows keep the volume residual, so the norm
  stagnates; use the correction. An *absolute* tolerance below ~1e-10 is
  never met because of the penalty round-off.
- **Forgetting `fNeedsSol` / `GetSolDimensions`** — empty `data.sol`.
- **`SetAllCreateFunctionsContinuous()` with a `TPZMatWithMem` material** —
  no memory items; `data.intGlobPtIndex` is -1.
- **Updating the memory inside the Newton loop** — `uⁿ` must only change
  after the step has converged.
- **`ELU` with `TPZSkylineStructMatrix`** — "Unknown decomposition type";
  the symmetric skyline only factorises with `ECholesky`/`ELDLt`.
