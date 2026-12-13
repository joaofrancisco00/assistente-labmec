# TLaplaceExample1 — API card

Generated from `Pre/TPZAnalyticSolution.h` — do not edit by hand.

Include: `"TPZAnalyticSolution.h"` (in C++ code: `#include "TPZAnalyticSolution.h"`)

Public methods (exact declarations from the header):
- `std::string Name()`
- `static EExactSol StringToExactSol(std::string name)`
- `TLaplaceExample1() : fCenter(3,0.), TPZAnalyticSolution()`
- `TLaplaceExample1(TPZFNMatrix<9,REAL> K, TPZFNMatrix<9,REAL> invK): fCenter(3,0.), TPZAnalyticSolution()`
- `void setPermeabilyTensor(TPZFNMatrix<9,REAL> K, TPZFNMatrix<9,REAL> invK)`
- `virtual ~TLaplaceExample1()`
- `TLaplaceExample1(const TLaplaceExample1 &cp)`
- `TLaplaceExample1 &operator=(const TLaplaceExample1 &copy)`
- `virtual void Solution(const TPZVec<REAL> &x, TPZVec<STATE> &u, TPZFMatrix<STATE> &gradu) const override`
- `template<class TVar> void uxy(const TPZVec<TVar> &x, TPZVec<TVar> &disp) const`
- `template<class TVar> void graduxy(const TPZVec<TVar> &x, TPZVec<TVar> &grad) const`
- `template<class TVar> static void Permeability(const TPZVec<TVar> &x, TVar &Elast)`
- `static void PermeabilityDummy(const TPZVec<REAL> &x, TPZVec<STATE> &result, TPZFMatrix<STATE> &deriv)`
- `template<class TVar> void SigmaLoc(const TPZVec<TVar> &x, TPZFMatrix<TVar> &sigma) const`
- `template<class TVar> void DivSigma(const TPZVec<REAL> &x, TVar &divsigma) const`
- `virtual void Force(const TPZVec<REAL> &x, TPZVec<STATE> &force) const override`
- `virtual void Sigma(const TPZVec<REAL> &x, TPZFMatrix<STATE> &tensor) const override`
