# Complete recipe: Custom single-space H1 material (`TPZMatBase`)

Complete program defining a custom H1 finite-element material deriving from
`TPZMatBase<STATE, TPZMatSingleSpaceT<STATE>>` for the 2D reaction-diffusion
equation `-∇²u + c·u = f` on `[0,1]²` with homogeneous Dirichlet boundary
conditions.

## Step by step

1. **Inheritance** — derive from `TPZMatBase<STATE, TPZMatSingleSpaceT<STATE>>`
   (include `"TPZMatBase.h"`, `"TPZMatSingleSpace.h"`, `"TPZMaterialDataT.h"`,
   `"TPZBndCondT.h"`).
2. **Mandatory overrides** — implement `Name()`, `Dimension()`,
   `NStateVariables()`, `NewMaterial()`, `Contribute(...)`, and
   `ContributeBC(...)`. For VTK post-processing also implement
   `VariableIndex`, `NSolutionVariables`, and `Solution`.
3. **Real `TPZMaterialDataT<STATE>` fields** — inside `Contribute`:
   - Shape functions: `data.phi` (`nshape × 1`, access `phi(i, 0)`).
   - Shape function gradients: **`data.dphix`** (`dim × nshape`, access
     `dphix(d, i)`) — note the member name is **`dphix`**, NEVER `dphi`!
   - Solution in `Solution(...)`: `data.sol[0][0]` (and gradient `data.dsol[0](d, 0)`).
4. **Boundary conditions** — in `ContributeBC`, impose Dirichlet (`bc.Type() == 0`)
   via penalty `TPZMaterial::fBigNumber` using `bc.Val2()[0]`, and Neumann
   (`bc.Type() == 1`) directly on `ef`.
5. **Mesh, solve and VTK** — standard H1 `TPZCompMesh`, `AutoBuild()`,
   `TPZLinearAnalysis` + `TPZSkylineStructMatrix<STATE>` + `ELDLt`, and
   `TPZVTKGenerator` exporting `"Solution"`.

## Complete code

```cpp
#include "pzgmesh.h"               // TPZGeoMesh
#include "TPZGeoMeshTools.h"       // TPZGeoMeshTools::CreateGeoMeshOnGrid
#include "MMeshType.h"             // MMeshType::ETriangular
#include "pzcmesh.h"               // TPZCompMesh
#include "TPZMatBase.h"            // TPZMatBase
#include "TPZMatSingleSpace.h"     // TPZMatSingleSpaceT
#include "TPZMaterialDataT.h"      // TPZMaterialDataT
#include "TPZBndCondT.h"           // TPZBndCondT
#include "TPZLinearAnalysis.h"     // TPZLinearAnalysis
#include "pzskylstrmatrix.h"       // TPZSkylineStructMatrix
#include "pzstepsolver.h"          // TPZStepSolver
#include "pzmanvector.h"           // TPZManVector
#include "pzfmatrix.h"             // TPZFMatrix
#include "pzvec.h"                 // TPZVec
#include "TPZVTKGenerator.h"       // TPZVTKGenerator
#include <iostream>
#include <string>

enum EMatid { ENone, EDomain, EBC };   // material ids: 0 is never used
constexpr int nThreads{4};

class TPZReactionDiffusionMat
    : public TPZMatBase<STATE, TPZMatSingleSpaceT<STATE>> {
    using TBase = TPZMatBase<STATE, TPZMatSingleSpaceT<STATE>>;

    int fDim{2};
    STATE fReaction{1.};
    STATE fRhs{1.};

public:
    TPZReactionDiffusionMat(int id, int dim, STATE reaction = 1., STATE rhs = 1.)
        : TBase(id), fDim(dim), fReaction(reaction), fRhs(rhs) {}

    std::string Name() const override { return "TPZReactionDiffusionMat"; }
    int Dimension() const override { return fDim; }
    int NStateVariables() const override { return 1; }

    TPZMaterial *NewMaterial() const override {
        return new TPZReactionDiffusionMat(*this);
    }

    void Contribute(const TPZMaterialDataT<STATE> &data, REAL weight,
                    TPZFMatrix<STATE> &ek, TPZFMatrix<STATE> &ef) override {
        const auto &phi = data.phi;      // nshape x 1
        const auto &dphix = data.dphix;  // dim x nshape (NOTE: dphix, NOT dphi!)
        const int nshape = phi.Rows();

        for (int i = 0; i < nshape; ++i) {
            ef(i, 0) += weight * fRhs * phi(i, 0);
            for (int j = 0; j < nshape; ++j) {
                STATE gradDot = 0.;
                for (int d = 0; d < fDim; ++d) {
                    gradDot += dphix(d, i) * dphix(d, j);
                }
                ek(i, j) += weight * (gradDot + fReaction * phi(i, 0) * phi(j, 0));
            }
        }
    }

    void ContributeBC(const TPZMaterialDataT<STATE> &data, REAL weight,
                      TPZFMatrix<STATE> &ek, TPZFMatrix<STATE> &ef,
                      TPZBndCondT<STATE> &bc) override {
        const auto &phi = data.phi;
        const int nshape = phi.Rows();
        const STATE v2 = bc.Val2()[0];

        if (bc.Type() == 0) {  // Dirichlet (penalty)
            for (int i = 0; i < nshape; ++i) {
                ef(i, 0) += TPZMaterial::fBigNumber * v2 * phi(i, 0) * weight;
                for (int j = 0; j < nshape; ++j) {
                    ek(i, j) += TPZMaterial::fBigNumber * phi(i, 0) * phi(j, 0) * weight;
                }
            }
        } else if (bc.Type() == 1) {  // Neumann
            for (int i = 0; i < nshape; ++i) {
                ef(i, 0) += v2 * phi(i, 0) * weight;
            }
        }
    }

    int VariableIndex(const std::string &name) const override {
        if (name == "Solution") return 1;
        return TBase::VariableIndex(name);
    }

    int NSolutionVariables(int var) const override {
        if (var == 1) return 1;
        return TBase::NSolutionVariables(var);
    }

    void Solution(const TPZMaterialDataT<STATE> &data, int var,
                  TPZVec<STATE> &solOut) override {
        if (var == 1) {
            solOut[0] = data.sol[0][0];
            return;
        }
        TBase::Solution(data, var, solOut);
    }
};

int main() {
    constexpr int dim{2};
    constexpr int pOrder{2};

    const TPZManVector<REAL, 3> minX = {0., 0., 0.};
    const TPZManVector<REAL, 3> maxX = {1., 1., 0.};
    const TPZManVector<int, 2> nDivs = {8, 8};
    const TPZManVector<int, 5> matIds = {EDomain, EBC, EBC, EBC, EBC};

    TPZGeoMesh *gmesh = TPZGeoMeshTools::CreateGeoMeshOnGrid(
        dim, minX, maxX, matIds, nDivs, MMeshType::ETriangular, true);

    auto *cmesh = new TPZCompMesh(gmesh);
    cmesh->SetDimModel(dim);
    cmesh->SetDefaultOrder(pOrder);
    cmesh->SetAllCreateFunctionsContinuous();

    auto *mat = new TPZReactionDiffusionMat(EDomain, dim, 1.0, 1.0);
    cmesh->InsertMaterialObject(mat);

    TPZFMatrix<STATE> val1(1, 1, 0.);
    TPZManVector<STATE, 1> val2 = {0.};
    auto *bnd = mat->CreateBC(mat, EBC, 0, val1, val2);
    cmesh->InsertMaterialObject(bnd);

    cmesh->AutoBuild();
    std::cout << "NEquations: " << cmesh->NEquations() << '\n';

    TPZLinearAnalysis an(cmesh);
    TPZSkylineStructMatrix<STATE> strmat(cmesh);
    strmat.SetNumThreads(nThreads);
    an.SetStructuralMatrix(strmat);

    TPZStepSolver<STATE> solver;
    solver.SetDirect(ELDLt);
    an.SetSolver(solver);

    an.Assemble();
    an.Solve();

    TPZVec<std::string> fields = {"Solution"};
    auto vtk = TPZVTKGenerator(cmesh, fields, "custom_material", 1);
    vtk.SetNThreads(nThreads);
    vtk.Do();

    delete cmesh;
    delete gmesh;
    return 0;
}
```

## Common mistakes

- Writing `data.dphi` instead of **`data.dphix`** — `TPZMaterialData` has `dphix`, not `dphi`.
- Accessing `data.sol(0)` instead of **`data.sol[0][0]`** (`TPZSolVec` is a vector of vectors).
- Forgetting `NewMaterial()`, `VariableIndex()`, `NSolutionVariables()`, or `Solution()`.
