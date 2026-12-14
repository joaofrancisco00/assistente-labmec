"""
gerar_cards.py  —  gera "cards de classe" (.md compactos) a partir dos headers reais.

Para cada classe pedida, lê o header apontado em
header_index/class_header_index.json (caminho relativo a base_de_dados/neopz/)
e extrai VERBATIM as declarações públicas de métodos/construtores —
nenhum caractere da assinatura é inventado: só linhas copiadas do header,
com comentários inline removidos e continuações unidas numa linha só.

Saída: wiki_neopz/wiki/classes/<Classe>.md  (indexada por indexer_wiki.py)

Uso:

    uv run gerar_cards.py TPZElasticity3D TPZCompMeshTools ...
    uv run gerar_cards.py --todas   # todas as classes com header + índice de métodos

Determinístico e idempotente: mesma entrada → mesmo arquivo.
"""
import json
import re
import sys
from pathlib import Path

HEADER_INDEX = Path("header_index/class_header_index.json")
COLLISIONS_INDEX = Path("header_index/collisions.json")
METHODS_INDEX = Path("banco_chroma_develop/class_methods_index.json")
NEOPZ_DIR = Path("base_de_dados/neopz")
SAIDA_DIR = Path("wiki_neopz/wiki/classes")

# especificadores de acesso no corpo da classe
_RE_ACESSO = re.compile(r"^\s*(public|private|protected)\s*:")
# início da declaração: `class Nome`, `struct Nome` ou `namespace Nome`
_RE_DECL = {
    "class":     re.compile(r"\bclass\s+{nome}\b"),
    "struct":    re.compile(r"\bstruct\s+{nome}\b"),
    "namespace": re.compile(r"\bnamespace\s+{nome}\b"),
}
_RE_COMENT = re.compile(r"//.*")


def _achar_corpo(linhas: list, nome: str):
    """Localiza a declaração de `nome` e devolve (tipo, indice do '{').

    Procura class/struct/namespace nessa ordem de preferência real:
    testa cada linha por qualquer um dos três e usa a primeira ocorrência.
    """
    padroes = {k: re.compile(p.pattern.format(nome=re.escape(nome)))
               for k, p in _RE_DECL.items()}
    for i, linha in enumerate(linhas):
        if linha.lstrip().startswith("//"):
            continue
        for tipo, pat in padroes.items():
            if pat.search(linha):
                # achar o '{' que abre o corpo (pode estar linhas abaixo)
                for j in range(i, len(linhas)):
                    if "{" in linhas[j]:
                        return tipo, j
                return None, None
    return None, None


def _limpa(linha: str) -> str:
    """Remove comentário inline e normaliza espaços."""
    return _RE_COMENT.sub("", linha).strip()


def extrair_publicos(linhas: list, nome: str) -> list:
    """Extrai declarações verbatim da seção public: do corpo de `nome`.

    Se não houver seção public: (struct/namespace), usa o corpo inteiro.
    Só guarda declarações que contêm '(' (métodos e construtores).
    """
    tipo, abre = _achar_corpo(linhas, nome)
    if tipo is None:
        return []

    # 1) coleta as linhas do corpo com o acesso vigente em cada uma
    prof = 0
    acesso = "public" if tipo in ("struct", "namespace") else "private"
    corpo = []          # (acesso, linha_limpa)
    tem_public = False
    for linha in linhas[abre:]:
        # remove comentários antes de contar chaves
        limpa = _RE_COMENT.sub("", linha)
        delta = limpa.count("{") - limpa.count("}")
        if prof == 1:
            m = _RE_ACESSO.match(limpa)
            if m:
                acesso = m.group(1)
                if acesso == "public":
                    tem_public = True
            elif limpa.strip():
                if "{" in limpa:
                    # bloco (enum, corpo inline): a continuação ocorre com
                    # prof>1 e não entra no corpo. Guarda o que vem antes
                    # do '{' (pode ser a assinatura) + sentinela de flush.
                    antes = limpa.split("{")[0].strip()
                    if antes:
                        corpo.append((acesso, antes))
                    corpo.append((acesso, "\x00"))
                else:
                    corpo.append((acesso, limpa))
        prof += delta
        if prof <= 0:
            break

    corpo = [l for a, l in corpo if not tem_public or a == "public"]

    # 2) junta declarações multi-linha: acumula até ';'
    decls = []
    buf = ""
    def _flush(buf):
        """Emite as declarações de `buf` (pode haver mais de uma por linha)."""
        for parte in re.sub(r"\s+", " ", buf).split(";"):
            parte = parte.strip()
            if "(" in parte and not parte.startswith(
                    ("if", "for", "while", "switch", "return")):
                decls.append(parte)

    for linha in corpo:
        linha = linha.strip()
        if linha == "\x00":          # corpo inline/enum: a assinatura já está em buf
            _flush(buf)
            buf = ""
            continue
        if not linha or linha.startswith("#") or linha.startswith("using ") \
                or linha.startswith("typedef") or linha.startswith("friend "):
            continue
        buf = (buf + " " + linha).strip() if buf else linha
        if ";" in linha:
            _flush(buf)
            buf = ""
    _flush(buf)
    return decls


_NOTAS_CARDS = {
    "TPZGenGrid3D": [
        "Structured 3D box mesh (`#include \"TPZGenGrid3D.h\"`): `TPZManVector<REAL,3> minX = {0.,0.,0.}, maxX = {1.,1.,1.}; TPZManVector<int,3> nel = {2,2,2}; TPZGenGrid3D gen(minX, maxX, nel, MMeshType::EHexahedral); TPZGeoMesh *gmesh = gen.BuildVolumetricElements(matId); gmesh = gen.BuildBoundaryElements(idZmin, idXmin, idYmin, idXmax, idYmax, idZmax);` (note the face order: zmin, xmin, ymin, xmax, ymax, zmax; it returns the same mesh). 2x2x2 hexahedra give 8 volume and 24 boundary elements. Other types: `MMeshType::ETetrahedral`, `EPrismatic`, `EPyramidal`.",
    ],
    "TPZRefPatternDataBase": [
        "Global object `gRefDBase` (`#include \"TPZRefPatternDataBase.h\"`). Before dividing elements with refinement patterns, register the uniform pattern of each element type used: `gRefDBase.InitializeUniformRefPattern(EQuadrilateral);` (or `ETriangle`, `ECube`, `ETetraedro`, `EOned`...), or all at once with `gRefDBase.InitializeAllUniformRefPatterns();`. Then `TPZStack<TPZGeoEl*> sons; gel->Divide(sons);` splits a quadrilateral into 4 sons.",
    ],
    "TPZStack": [
        "Growable vector (`#include \"pzstack.h\"`), derived from `TPZManVector`: `TPZStack<int> st; st.Push(1); st.push_back(2); st.Peek()` (last element, by reference), `st.Pop()` (removes and returns it), `st.NElements()`. Used for output lists such as `TPZStack<TPZGeoEl*> sons; gel->Divide(sons);`.",
    ],
    "TPZMaterial": [
        "Base of every material (`#include \"TPZMaterial.h\"`). From a mesh: `TPZMaterial *mat = cmesh->FindMaterial(id);` then `mat->Id()`, `mat->Dimension()`, `mat->NStateVariables()`, `mat->Print(std::cout)`. Boundary conditions are also materials: `cmesh->FindMaterial(bcId)` returns the `TPZBndCondT` object.",
    ],
    "TPZIntPoints": [
        "Integration rule of a computational element (`#include \"tpzintpoints.h\"`): `const TPZIntPoints &rule = cel->GetIntegrationRule(); TPZManVector<REAL,3> qsi(dim); REAL w; for (int ip = 0; ip < rule.NPoints(); ip++) { rule.Point(ip, qsi, w); ... }`. Points and weights are in the MASTER element (a quadrilateral's weights sum to 4, the area of [-1,1]^2): for a physical integral multiply `w` by the Jacobian determinant from `gel->Jacobian(qsi, jac, axes, detjac, jacinv)`.",
    ],
    "TPZMatrixSolver": [
        "Base of `TPZStepSolver` (`#include \"TPZMatrixSolver.h\"`). After `an.SetSolver(step); an.Run();` the solver used by a `TPZLinearAnalysis` is `TPZMatrixSolver<STATE> &ms = an.MatrixSolver<STATE>();` and the assembled (and possibly factorized) matrix is `ms.Matrix()` (a `TPZAutoPointer<TPZMatrix<STATE>>`): `ms.Matrix()->Rows()` equals `cmesh->NEquations()`.",
    ],
    "TPZInterpolationSpace": [
        "To change the polynomial order of ONE computational element after `AutoBuild()`: `TPZInterpolationSpace *isp = dynamic_cast<TPZInterpolationSpace *>(cel); isp->PRefine(newOrder);` then, after the loop, `cmesh->ExpandSolution();`. `SetPreferredOrder` only records the preferred order used when connects are created — it does NOT change an element that already exists. The element center for a selection test: `TPZManVector<REAL, 3> qsi(gel->Dimension()), xc(3); gel->CenterPoint(gel->NSides() - 1, qsi); gel->X(qsi, xc);`.",
    ],
    "TPZVTKGenerator": [
        "`SetSolution`, `Generate`, `Write`, `Export` do NOT exist — the solution is already stored in `TPZCompMesh` after `an.Solve()`; pass `an.Mesh()` (or `cmesh`) to the constructor and call `vtk.Do()`.",
    ],
    "TPZGeoMesh": [
        "Evaluate the solution at a physical point x (element unknown): `const int dim = 2; TPZManVector<REAL, 3> x = {0.5, 0.5, 0.}, qsi(dim, 0.); int64_t start = 0; while (gmesh->Element(start)->Dimension() != dim) start++; TPZGeoEl *gel = gmesh->FindElement(x, qsi, start, dim);` — returns the element of dimension `targetDim` that contains x and fills `qsi` with its parametric coordinates. `start` MUST be the index of an element of dimension `dim` (starting from a boundary element triggers `DebugStop`). Then `TPZCompEl *cel = gel->Reference(); TPZManVector<STATE, 3> sol(1); cel->Solution(qsi, cel->Material()->VariableIndex(\"Solution\"), sol);` (`cmesh->LoadReferences()` first if the geometric mesh is shared by several computational meshes). `Locate`, `FindPoint`, `PointLocation` do NOT exist. `FindElement` takes `x` and `qsi` by NON-const reference (`TPZVec<REAL> &`): a function that receives the point as `const TPZVec<REAL> &x` must copy it first (`TPZManVector<REAL, 3> xc(x);`), or it does not compile.",
        "`NodeVec().PushBack`, `NodeVec().Append`, `ElementVec().PushBack`, `AddNode`, `AddElement` do NOT exist, and `CreateUniqueNodeId()` does NOT allocate a node in `NodeVec()`.",
        "To add a node: `int64_t idx = gmesh->NodeVec().AllocateNewElement(); gmesh->NodeVec()[idx].Initialize(coord, *gmesh);`.",
        "To create an element: `int64_t elIdx = -1; gmesh->CreateGeoElement(ETriangle, nodeIndices, matId, elIdx);` (4 args; 1st arg is `MElementType` such as `ETriangle` or `EQuadrilateral` from `pzeltype.h`, NEVER `TPZTriangle::ClassId()`; 4th arg is an `int64_t` variable by reference, NEVER `-1`).",
    ],
    "TPZManVector": [
        "No constructor takes 3+ element values in parentheses `TPZManVector<REAL, 3> v(x, y, z)` — use brace initializer list `TPZManVector<REAL, 3> v = {x, y, z};` or `TPZManVector<REAL, 3> v(3, 0.0);`.",
    ],
    "TPZCompMeshTools": [
        "Canonical static condensation sequence on `TPZCompMesh *cmesh`: `TPZCompMeshTools::GroupElements(cmesh); TPZCompMeshTools::CreatedCondensedElements(cmesh, true);` (or `TPZCompMeshTools::CondenseElements(cmesh, 0, true);`), then solve with `TPZLinearAnalysis an(cmesh); an.Assemble(); an.Solve();`, then `TPZCompMeshTools::UnCondensedElements(cmesh);`.",
        "`TPZLinearAnalysis::SetMaterial` and `TPZNonLinMultGridAnalysis` do NOT exist — materials belong in `cmesh->InsertMaterialObject(mat)`.",
    ],
    "TPZBndCondT": [
        "Never instantiate directly with `new TPZBndCondT` — always create via `TPZBndCondT<STATE> *bc = mat->CreateBC(mat, bcId, bcType, val1, val2);` and insert with `cmesh->InsertMaterialObject(bc);` (types: 0 = Dirichlet, 1 = Neumann, 2 = Robin/mixed).",
        "For position-dependent (non-constant) boundary conditions, call `bc->SetForcingFunctionBC(bcFunc, pOrder);` where `bcFunc` takes 3 arguments: `[](const TPZVec<REAL> &loc, TPZVec<STATE> &val, TPZFMatrix<STATE> &deriv) { val[0] = ...; }`. (`SetForcingFunction` with 2 args is for domain materials, NOT `TPZBndCondT`).",
        "Boundary condition object (`#include \"TPZBndCondT.h\"`), created by the material: `TPZFMatrix<STATE> val1(1,1,0.); TPZManVector<STATE,1> val2(1,0.); TPZBndCondT<STATE> *bc = mat->CreateBC(mat, bcId, type, val1, val2); cmesh->InsertMaterialObject(bc);`. Read back: `bc->Id()`, `bc->Type()`, `bc->Val1()`, `bc->Val2()[0]`, `bc->Material()` (the volume material). Space-dependent values: `bc->SetForcingFunctionBC(f, pOrder)`.",
    ],
    "TPZHDivApproxCreator": [
        "Static condensation of a mixed problem: call `hdivCreator.SetShouldCondense(true);` (from `TPZApproxCreator`) BEFORE `CreateApproximationSpace()`; it groups and condenses the element-internal flux unknowns. Materials and boundary conditions go into the CREATOR before that call: `hdivCreator.InsertMaterialObject(mat); hdivCreator.InsertMaterialObject(bc);` — never into the multiphysics mesh afterwards. Typical setup: `TPZHDivApproxCreator hdivCreator(gmesh); hdivCreator.SetProbType(ProblemType::EDarcy); hdivCreator.SetDefaultOrder(pOrder); hdivCreator.SetShouldCondense(true); ... TPZMultiphysicsCompMesh *cmesh = hdivCreator.CreateApproximationSpace();`.",
        "Set polynomial order with `hdivCreator.SetDefaultOrder(pOrder);` (`HdivFamily()` is a getter taking 0 args; to change family call `SetHdivFamily(HDivFamily::EHDivStandard)` with values from `TPZEnumApproxFamily.h`: `EHDivStandard`, `EHDivConstant`, `EHDivKernel`).",
    ],
    "TPZLogger": [
        "`pzlog.h` exists in EVERY NeoPZ build: include it unconditionally (`#include \"pzlog.h\"`), never inside `#ifdef PZ_LOG`. `PZ_LOG` is defined in `pz_config.h`, which `pzlog.h` itself includes, so `#ifdef PZ_LOG` before that include is always false and logging never turns on.",
        "Only the `TPZLogger` class and the `LOGPZ_DEBUG`/`LOGPZ_INFO` macros depend on the build (`-DUSING_LOG4CXX=ON` defines `PZ_LOG`): put the logger declaration, `TPZLogger::InitializePZLOG()` and those calls inside `#ifdef PZ_LOG ... #endif`. `LOGPZ_WARN`/`LOGPZ_ERROR`/`LOGPZ_FATAL` exist in both builds.",
        "`TPZLogger()` (default constructor) does NOT exist: `TPZLogger logger(\"myapp.solver\");`. Test `logger.isDebugEnabled()` before building the message.",
    ],
    "TPZEigenAnalysis": [
        "Unrelated to the Eigen3 library: it solves eigen*value* problems and needs LAPACK (`PZ_USING_LAPACK`), not `USING_EIGEN`. Never guard it with `#ifdef PZ_USING_EIGEN`.",
        "Results after `an.Assemble(); an.Solve();`: `TPZVec<CSTATE> &w = an.GetEigenvalues();` and `TPZFMatrix<CSTATE> &v = an.GetEigenvectors();` (from `TPZEigenAnalysisBase`; `Eigenvalues()`/`Eigenvectors()` without `Get` do NOT exist).",
        "`EigenSolver()` is a template: `an.EigenSolver<STATE>()` — `an.EigenSolver()` without `<STATE>` does not compile. Eigenvalues are complex: `TPZVec<CSTATE> w`, never `TPZVec<STATE>`.",
        "A generalised problem K x = lambda M x in `TPZEigenAnalysis` needs a material implementing `TPZMatGeneralisedEigenVal`; `TPZMatPoisson` is not one. For a small problem assemble K and M with `TPZFStructMatrix` and use `TPZLapackEigenSolver` directly (see the metis-lapack-eigen recipe).",
    ],
    "TPZLapackEigenSolver": [
        "Unrelated to the Eigen3 library: needs LAPACK (`#ifdef PZ_USING_LAPACK`).",
        "Accepts ONLY a dense `TPZFMatrix` (`TPZFStructMatrix<STATE>`, `#include \"pzfstrmatrix.h\"`) or a symmetric band `TPZSBMatrix`. With `TPZSkylineStructMatrix`, `TPZSpStructMatrix` or `TPZSSpStructMatrix` it aborts at run time with `ERROR:Unsupported type` (`DebugStop`). For a large sparse problem use `TPZKrylovEigenSolver<STATE>`.",
        "`SolveEigenProblem(A, w)` / `SolveGeneralisedEigenProblem(A, B, w)` are protected. Public flow: `eig.SetMatrixA(new TPZFMatrix<STATE>(K)); eig.SetMatrixB(new TPZFMatrix<STATE>(M)); eig.SetAsGeneralised(true); TPZVec<CSTATE> w; eig.Solve(w);` (eigenvalues are complex: `CSTATE`).",
    ],
    "TPZGeoMeshTools": [
        "Boundary ids of `CreateGeoMeshOnGrid(dim, minX, maxX, matIds, nDivs, meshType, true)`: in 2D `matIds = {domain, bottom (y min), right (x max), top (y max), left (x min)}`; in 3D `matIds = {domain, z min, x min, y min, x max, y max, z max}` (7 entries; the top face z = max is the LAST one).",
        "1D mesh on [x0, x1] with n elements: `TPZManVector<int, 3> matIds = {EDomain, EBCLeft, EBCRight}; TPZGeoMesh *gmesh = TPZGeoMeshTools::CreateGeoMesh1D(0., 1., n, matIds, true);` (matids has 3 entries with boundary point elements, 1 without; it leaves `gmesh->Dimension()` at -1, so call `gmesh->SetDimension(1);` or pass the dimension explicitly). NEVER `CreateGeoMeshOnGrid(1, ...)` and NEVER `MMeshType::ENoType`.",
        "`CreateGeoMeshOnGrid` ONLY supports `dim = 2` or `dim = 3` (calling it with `dim = 1` triggers `DebugStop()` at runtime). For 1D meshes, use `TPZGeoMeshTools::CreateGeoMesh1D(...)` or allocate nodes manually (`gmesh->NodeVec().AllocateNewElement()`) and create `EOned` elements with `gmesh->CreateGeoElement(EOned, nodeIndices, matId, elIndex)`.",
    ],
    "TPZElasticity2D": [
        "E, nu and the body force go ONLY in the constructor: `auto *mat = new TPZElasticity2D(EDomain, E, nu, fx, fy, planeStress);` (`planeStress` 1 = plane stress, 0 = plane strain; thickness is 1; self-weight is `fy = -rho * g`). `SetYoungModulus`, `SetPoissonRatio`, `SetThickness`, `SetE`, `SetNu`, `SetDensity`, `SetGravity` do NOT exist, and `SetElasticity(E, nu)` does not reach the constitutive law (stresses come out zero).",
        "Boundary conditions `mat->CreateBC(mat, id, type, val1, val2)` with `TPZFMatrix<STATE> val1(2, 2, 0.)` and `TPZManVector<STATE, 2> val2`: **0** = imposed displacement (ux, uy) (clamped = 0, 0); **1** = traction (tx, ty) per unit length (free side = 0, 0; tip load P on a side of height H = (0, -P/H)); **2** = springs (val1) + traction; **3** = roller, zero displacement in the directions where val2 is non-zero ((1, 0) fixes ux); **4** = stress tensor in val1.",
        "Post-processing names: `\"Displacement\"`, `\"SigmaX\"`, `\"SigmaY\"`, `\"TauXY\"`, `\"Stress\"`, `\"Strain\"` (not `\"Solution\"`). Cantilever, plate and tip-deflection check: `cantilever-beam-plate-complete-recipe.md`.",
    ],
    "TPZElasticity3D": [
        "E, nu and the body force go in the constructor: `TPZManVector<STATE, 3> force = {0., 0., -rho * g}; auto *mat = new TPZElasticity3D(EDomain, E, nu, force);` (`force` must be an lvalue). There is no `SetYoungModulus`, `SetPoissonRatio`, `SetDensity` or `SetGravity`.",
        "Boundary conditions: `TPZFMatrix<STATE> val1(3, 3, 0.)`, `TPZManVector<STATE, 3> val2`; types **0** = imposed displacement, **1** = traction, **2** = springs, **3** = zero displacement in the directions where val2 is non-zero, **4** = stress tensor in val1, **5**/**6** = Dirichlet on x only / y only.",
    ],
    "TPZGeoEl": [
        "Measure of an element: `gel->Volume()` (area in 2D, length in 1D, volume in 3D); one side: `gel->SideArea(side)`. `TPZGeoEl::Area()` does NOT exist; the total of a material is `gmesh->Area(matid)`.",
    ],
    "TPZCompMesh": [
        "Error of each element: size the element solution before the error loop, then read it by element index: `TPZManVector<REAL, 3> errors(3, 0.); cmesh->ExpandElementSolution(errors.size()); an.SetExact(exact, pOrder); an.PostProcessError(errors, true); TPZFMatrix<STATE> &elErr = cmesh->ElementSolution(); REAL l2OfEl = elErr(cel->Index(), 1);` (columns are the material's error norms; for Poisson [1] = L2). Do not call `cel->EvaluateError` yourself.",
        "Integral of a post-processing variable over some materials: `const std::set<int> domain = {EDomain}; TPZVec<STATE> v = cmesh->Integrate(\"Solution\", domain);` (one entry per component; `an.Integrate(...)` is the same). Per element: `cel->IntegrateSolution(cel->Material()->VariableIndex(\"Solution\"))`. No hand-written quadrature loop is needed.",
    ],
    "TPZGmshReader": [
        "Reads Gmsh `.msh` files (format 3 or 4, detected from the file): `TPZGmshReader reader; TPZGeoMesh *gmesh = reader.GeometricGmshMesh(\"mesh.msh\");`. `ReadGmsh`, `LoadMesh`, `Read` do NOT exist. Every domain and boundary entity must belong to a Physical Group in Gmsh, otherwise it gets no material id.",
        "Two ways to map Physical Names to material ids: (A) choose the ids BEFORE reading: `TPZManVector<std::map<std::string, int>, 4> dim_name_tag(4); dim_name_tag[2][\"Domain\"] = EDomain; dim_name_tag[1][\"Boundary\"] = EBC; reader.SetDimNamePhysical(dim_name_tag); TPZGeoMesh *gmesh = reader.GeometricGmshMesh(\"mesh.msh\", nullptr, false);` (the 3rd argument `false` skips elements of groups not in the map); (B) read the tags stored in the file: `TPZGeoMesh *gmesh = reader.GeometricGmshMesh(\"mesh.msh\"); auto &names = reader.GetDimNamePhysical(); int domainId = names[2][\"Domain\"];`.",
    ],
    "TPZKrylovEigenSolver": [
        "Arnoldi (Krylov) eigensolver for large sparse problems (`#include \"TPZKrylovEigenSolver.h\"`): it only needs products with the matrix, so sparse or skyline structural matrices are fine. `TPZKrylovEigenSolver<STATE> solver; solver.SetNEigenpairs(nev); solver.SetKrylovDim(10 * nev); solver.SetAsGeneralised(false);` then `an.SetSolver(solver);`. For eigenvalues near a target use shift-and-invert: `TPZSTShiftAndInvert<STATE> st; st.SetShift(target); solver.SetSpectralTransform(st);` (`TPZSpectralTransform.h`).",
    ],
    "TPZVec": [
        "Base of `TPZManVector` and `TPZStack` (`#include \"pzvec.h\"`). Size: `v.NElements()` or `v.size()`. Element access `v[i]` (no `at`). Range-for works: `for (REAL x : v)`. Grow/shrink: `v.Resize(n)`, `v.Resize(n, value)` or `v.resize(n)` (lower-case `resize` takes ONE argument only). Fill: `v.Fill(value)`. It also has `push_back`, `clear` and `insert(iterator, value)`. `assign`, `emplace_back`, `erase`, `empty`, `data`, `at`, `reserve` do NOT exist.",
        "Use `TPZVec<T> &` for function parameters and `TPZManVector<T, N>` for local storage (`TPZManVector<REAL, 3> x(3, 0.);`). `TPZStack<T>` adds `Push(obj)`, `Pop()` and `Peek()` (`#include \"pzstack.h\"`).",
    ],
    "TPZAdmChunkVector": [
        "Container returned by `gmesh->ElementVec()` (`TPZGeoEl *`), `gmesh->NodeVec()` (`TPZGeoNode`), `cmesh->ElementVec()` (`TPZCompEl *`) and `cmesh->ConnectVec()` (`TPZConnect`). Size: `.NElements()` (there is NO `size()`, `push_back`, `GetElementVector` or `begin()+i` arithmetic on indices). Access by index `vec[i]`; range-for works: `for (TPZGeoEl *gel : gmesh->ElementVec()) { if (!gel) continue; ... }`.",
        "Element slots can be empty (deleted or refined elements leave a free slot), so ALWAYS test `if (!gel) continue;` / `if (!cel) continue;` in the loop. New nodes: `int64_t id = gmesh->NodeVec().AllocateNewElement(); gmesh->NodeVec()[id].Initialize(coord, *gmesh);`.",
    ],
    "TPZFMatrix": [
        "Dense matrix (`#include \"pzfmatrix.h\"`), also the type of solution and load vectors (`TPZFMatrix<STATE> &sol = an.Solution();` is an `neq x 1` matrix). Sizes: `M.Rows()`, `M.Cols()` (no `rows()`, `cols()`, `size()`). Entries: `M(i, j)` (or `M(i)` for column 0), `M.GetVal(i, j)`, `M.PutVal(i, j, v)`. Constructor `TPZFMatrix<STATE> M(rows, cols, initial);`.",
        "`M.Resize(r, c)` keeps the old values, `M.Redim(r, c)` resets everything to zero, `M.Zero()` zeroes. Product `A.Multiply(B, C);` writes `C = A*B` (C is resized); transpose `A.Transpose(&At);` (pointer argument). Print with `M.Print(\"name\", std::cout);`.",
    ],
    "TPZFNMatrix": [
        "`TPZFMatrix` with N entries of stack storage (`#include \"pzfmatrix.h\"`). The template order is `TPZFNMatrix<N, TVar>`: the storage size comes FIRST (`TPZFNMatrix<9, STATE> K(3, 3, 0.);`, TVar defaults to REAL). It grows to the heap if needed and has the same interface as `TPZFMatrix` (`Rows()`, `Cols()`, `M(i, j)`, `Zero()`).",
    ],
    "TPZCompEl": [
        "Loop over computational elements: `for (TPZCompEl *cel : cmesh->ElementVec()) { if (!cel) continue; TPZGeoEl *gel = cel->Reference(); ... }`. Useful members: `cel->Index()`, `cel->Dimension()`, `cel->Material()` (pointer, `->Id()`), `cel->NConnects()`, `cel->Connect(i)` (`TPZConnect &`), `cel->ConnectIndex(i)` (index into `cmesh->ConnectVec()`).",
        "Value at a point of the element: `TPZManVector<REAL, 3> qsi(dim, 0.); TPZManVector<STATE, 1> u(1); cel->Solution(qsi, mat->VariableIndex(\"Solution\"), u);` (qsi are parametric coordinates of the element, e.g. from `gmesh->FindElement`; signature `Solution(TPZVec<REAL> &qsi, int var, TPZVec<STATE> &sol)`). Changing the polynomial order (`PRefine`) is NOT on `TPZCompEl`: cast to `TPZInterpolatedElement`.",
    ],
    "TPZInterpolatedElement": [
        "H1 computational element (`#include \"pzintel.h\"`). p-refinement of one element: `auto *intel = dynamic_cast<TPZInterpolatedElement *>(cel); if (intel) intel->PRefine(newOrder);` and, after the loop, `cmesh->ExpandSolution();` before assembling again (the number of equations grows). Current order: `intel->GetPreferredOrder()`. The neighbours' shared sides get the compatible order automatically.",
    ],
    "TPZConnect": [
        "A connect is a group of shape functions (`#include \"pzconnect.h\"`): `TPZConnect &c = cel->Connect(i);` (same object as `cmesh->ConnectVec()[cel->ConnectIndex(i)]`). `c.SequenceNumber()` (block in the global system), `c.Order()`, `c.NShape()`, `c.NState()` (returns `unsigned char`: print it as `int(c.NState())`), `c.NDof()` (= NShape * NState), `c.IsCondensed()`, `c.HasDependency()` (hanging side constraint). Number of equations of the mesh: `cmesh->NEquations()`.",
    ],
    "TPZSSpStructMatrix": [
        "Symmetric sparse structural matrix (`#include \"TPZSSpStructMatrix.h\"`): its matrix is solved by MKL Pardiso, so it only runs when NeoPZ was built with MKL. For code that runs with or without MKL, guard both the include and the declaration and fall back to skyline: `#ifdef PZ_USING_MKL` / `#include \"TPZSSpStructMatrix.h\"` / `#else` / `#include \"pzskylstrmatrix.h\"` / `#endif`, then `#ifdef PZ_USING_MKL TPZSSpStructMatrix<STATE> strmat(cmesh); #else TPZSkylineStructMatrix<STATE> strmat(cmesh); #endif an.SetStructuralMatrix(strmat);` with `solver.SetDirect(ECholesky)` (or `ELDLt`) in both branches.",
    ],
    "TPZSkylineStructMatrix": [
        "Parallel assembly: threads are set on the structural matrix, then the matrix goes to the analysis: `TPZLinearAnalysis an(cmesh); TPZSkylineStructMatrix<STATE> strmat(cmesh); strmat.SetNumThreads(4); an.SetStructuralMatrix(strmat); an.Assemble();`. The threading scheme is the 2nd template argument: `TPZStructMatrixOR<STATE>` (default, elements pulled from a queue) or `TPZStructMatrixOT<STATE>` (graph colouring, `#include \"pzstrmatrixot.h\"`): `TPZSkylineStructMatrix<STATE, TPZStructMatrixOT<STATE>> strmat(cmesh);`. `TPZStructMatrixOR`/`TPZStructMatrixOT` alone are not structural matrices and cannot be passed to `SetStructuralMatrix`; `TPZLinearAnalysis` has no `SetNumThreads`. Post-processing threads: `an.SetThreadsForError(n)`, `vtk.SetNThreads(n)`.",
    ],
    "TPZLinearAnalysis": [
        "Inherits from `TPZAnalysis` (so these real methods are available on `TPZLinearAnalysis` even though declared in `TPZAnalysis.h`): `SetExact(std::function<void(const TPZVec<REAL> &loc, TPZVec<STATE> &u, TPZFMatrix<STATE> &gradU)> exact, int pOrder)`, `PostProcessError(TPZVec<REAL> &errors, bool store_error = true, std::ostream &out = std::cout)`, `SetStructuralMatrix`, `SetSolver`, `Assemble`, `Solve`, `Run`, `Solution`.",
        "To compute exact L2/H1 errors: call `an.SetExact(exactSol, pOrder);` and **pre-allocate `errors` with size 3**: `TPZManVector<REAL, 3> errors(3, 0.0); an.PostProcessError(errors, false);` (`ComputeErrors` and `EvaluateError` do NOT exist). **CRITICAL:** passing an empty `TPZVec<REAL> errors;` crashes at runtime with `DebugStop` (`nerrors 3 true_error.NElements 0`).",
    ],
    "TPZMatPoisson": [
        "Solves -div(grad u) = f with coefficient 1. `SetParameters`, `SetConductivity`, `SetK`, `SetPermeability`, `SetDiffusion` do NOT exist. For a conductivity k (heat) or a permeability use `TPZDarcyFlow`, the same H1 problem -div(k grad u) = f: `auto *mat = new TPZDarcyFlow(EDomain, dim); mat->SetConstantPermeability(k);` (`#include \"DarcyFlow/TPZDarcyFlow.h\"`). Otherwise divide the source and the Neumann fluxes by k. `SetScaleFactor` is not a conductivity: it multiplies both the matrix and the right-hand side.",
        "Robin condition (du/dn + alpha u = g): type 2 of `TPZMatPoisson` is broken, but `TPZDarcyFlow` implements it: `TPZFMatrix<STATE> val1(1, 1, alpha); TPZManVector<STATE, 1> val2 = {g}; mat->CreateBC(mat, id, 2, val1, val2);` with `mat` a `TPZDarcyFlow` (it imposes k du/dn + alpha u = g; types 0 and 1 work as in Poisson).",
        "Complex unknowns (Helmholtz...): `CSTATE` is `std::complex<STATE>`. Create the mesh as complex and use `CSTATE` everywhere: `auto *cmesh = new TPZCompMesh(gmesh, true); auto *mat = new TPZMatPoisson<CSTATE>(id, dim); TPZFMatrix<CSTATE> val1(1, 1, 0.); TPZManVector<CSTATE, 1> val2 = {CSTATE(1., 0.)}; TPZSkylineStructMatrix<CSTATE> strmat(cmesh); TPZStepSolver<CSTATE> solver; solver.SetDirect(ELDLt);` and `TPZFMatrix<CSTATE> &u = an.Solution();`. Without the `true` the analysis aborts with 'Incompatible types'.",

        "Boundary condition types of `mat->CreateBC(mat, bcId, type, val1, val2)` in `TPZMatPoisson` (from `ContributeBC`): **0 = Dirichlet** u = val2[0], imposed by penalty (`TPZMaterial::fBigNumber`); val1 is not used. **1 = Neumann**: prescribed normal flux k du/dn = val2[0] added to the load vector; val1 is not used. **2**: penalty-based and incomplete in `TPZMatPoisson` (it multiplies `fBigNumber` by val1 and falls through to a 'not implemented' message), so it is NOT a usable Robin condition: for a Robin/mixed condition derive your own material and override `ContributeBC`. val1 is a `TPZFMatrix<STATE>(1, 1, 0.)` and val2 a `TPZManVector<STATE, 1>` (a `TPZFMatrix` val2 does not compile).",
        "Dirichlet penalty: the value is `TPZMaterial::fBigNumber` (a per-material member, default 1e11 for double). Change it with the public setter on the DOMAIN material before building the mesh: `mat->SetBigNumber(1e8);` (`BigNumber()` reads it). No derived class is needed.",
        "Integration order: `SetForcingFunction(f, pOrder)` — the 2nd argument is the polynomial order of the source used to raise the quadrature: the element integrates with roughly p_element + pOrder (`IntegrationRuleOrder`). For a non-polynomial source (sin, exp) pass a higher value, e.g. `mat->SetForcingFunction(f, 6);`. Same for `bc->SetForcingFunctionBC(g, pOrder)` and `mat->SetExactSol(u, pOrder)`. Raising the element order p also raises it, but costs extra unknowns.",
        "VTK / `Solution` variable names: `\"Solution\"` (scalar u) and `\"Derivative\"` (gradient vector) — e.g. `TPZVec<std::string> fields = {\"Solution\", \"Derivative\"};`. `\"Sol\"`, `\"State\"`, `\"Flux\"`, `\"Pressure\"` do NOT exist for `TPZMatPoisson`.",
        "`TPZMatPoisson` solves only -div(grad u) = f (diffusion scaled by `SetScaleFactor`), with no convection or reaction term and no diffusion coefficient setter: for convection-diffusion derive your own material from `TPZMatPoisson<STATE>` and override `Contribute` using the real shape data (`data.phi`, `data.dphix` converted with `TPZAxesTools<REAL>::Axes2XYZ`), never placeholder zeros.",
        "Inherits `SetForcingFunction`, `CreateBC` from `TPZMaterialT`/`TPZMatBase` and `SetExactSol` from `TPZMatErrorSingleSpace<STATE>`; exact errors are computed via `TPZLinearAnalysis::SetExact(...)` + `TPZManVector<REAL, 3> errors(3, 0.0); an.PostProcessError(errors, false);` (always pre-allocate `errors` with size 3).",
    ],
    "TPZDarcyFlow": [
        "H1 Darcy or heat conduction with coefficient k: -div(k grad u) = f. Boundary types: **0** Dirichlet u = val2[0]; **1** Neumann k du/dn = val2[0] (outward); **2** Robin k du/dn + val1(0,0) u = val2[0]. Post-processing: `\"Solution\"`/`\"Pressure\"`, `\"Derivative\"`, `\"Flux\"` (= -k grad u).",
        "Always call `mat->SetConstantPermeability(k);` in H1 Darcy. Inherits `SetForcingFunction` and `CreateBC` from `TPZMatBase`; exact errors are computed via `TPZLinearAnalysis::SetExact(exactSol, pOrder)` + `TPZManVector<REAL, 3> errors(3, 0.0); an.PostProcessError(errors, false);` (**always** pre-allocate `errors` with size 3 — an empty `TPZVec<REAL> errors;` triggers `DebugStop`; do NOT call `EvaluateError` directly on `TPZCompMesh`).",
    ],
    "TPZMaterialDataT": [
        "Inherits all geometry/shape public members from `TPZMaterialData`: `phi` (N×1 shape functions), `dphix` (dim×N derivatives in element axes — note the name is `dphix`, NOT `dphi`! Convert to global XYZ with `TPZAxesTools<REAL>::Axes2XYZ(data.dphix, dphix_xyz, data.axes)`), `divphi`, `curlphi`, `axes`, `jacobian`, `jacinv`, `detjac`, `x`, `normal`, `HSize`.",
        "Solution members on `TPZMaterialDataT<TVar>`: `sol` (`sol[0][0]` for 1st scalar solution), `dsol` (`dsol[0](d, 0)` for derivative d of 1st solution), `divsol`, `curlsol`.",
    ],
    "TPZH1ApproxCreator": [
        "MUST call `h1Creator.SetProbType(ProblemType::EDarcy);` (for scalar H1 problems like Poisson/Darcy) or `ProblemType::EElastic` BEFORE `CreateClassicH1ApproximationSpace()` or `CreateApproximationSpace()`; omitting `SetProbType` aborts at runtime with `DebugStop(\"You have to set a proper problem type!\")`.",
        "Also call `h1Creator.SetDefaultOrder(pOrder);`, `h1Creator.InsertMaterialObject(mat);`, `h1Creator.InsertMaterialObject(bc);`, and `TPZCompMesh *cmesh = h1Creator.CreateClassicH1ApproximationSpace();` for a standard single-space H1 mesh.",
    ],
    "TPZHCurlProjection": [
        "The target function passed to `SetForcingFunction([](const TPZVec<REAL> &x, TPZVec<STATE> &res) { ... }, pOrder)` receives `res` sized to `fDim + fCurlDim` (**3 entries in 2D**: `res[0], res[1]` = 2D vector field and `res[2]` = scalar z-curl; **6 entries in 3D**: `res[0..2]` = field and `res[3..5]` = 3D curl). Do NOT access beyond `res.size()-1`, and always call `SetAllCreateFunctionsHCurl()` + `AutoBuild()`.",
    ],
    "TPZGeoElSide": [
        "`Element()` takes **0 arguments**: write `TPZGeoEl *el = side.Element();` (NEVER `side.Element(gmesh)`!).",
        "To iterate over all geometric neighbors of `(gel, side)`: `TPZGeoElSide start(gel, side); TPZGeoElSide neigh = start.Neighbour(); while (neigh != start) { TPZGeoEl *nel = neigh.Element(); int nside = neigh.Side(); neigh = neigh.Neighbour(); }`.",
    ],
    "TPZEquationFilter": [
        "`TPZStructMatrix` is an **abstract** base class — NEVER declare `TPZStructMatrix strmat(cmesh);`. Instantiate a concrete matrix such as `TPZSkylineStructMatrix<STATE> strmat(cmesh);` or `TPZSpStructMatrix<STATE> strmat(cmesh);` and configure `TPZEquationFilter filter(cmesh->NEquations()); filter.SetActiveEquations(activeEqs); strmat.EquationFilter() = filter;`.",
    ],
    "TPZStructMatrix": [
        "Non-symmetric systems (convection, non-symmetric Newton Jacobian): `TPZSkylineNSymStructMatrix<STATE> strmat(cmesh);` (`#include \"TPZSkylineNSymStructMatrix.h\"`, always available) with `solver.SetDirect(ELU)`; or `TPZSpStructMatrix<STATE>` (`#include \"TPZSpStructMatrix.h\"`, sparse; a direct LU solve needs MKL/Pardiso); `TPZFStructMatrix<STATE>` (dense, small problems) and `TPZBandStructMatrix<STATE>` (`pzbstrmatrix.h`, banded) also take ELU. `TPZSkylineStructMatrix` and `TPZSSpStructMatrix` are SYMMETRIC storage: never pair them with a non-symmetric operator. ECholesky/ELDLt assume symmetry.",
        "Pass the structural matrix by reference: `an.SetStructuralMatrix(strmat);` — NEVER `an.SetStructuralMatrix(&strmat)` with a stack object (the pointer overload takes ownership through `TPZAutoPointer` and frees it twice).",
        "Abstract base class — NEVER instantiate `TPZStructMatrix` directly. Use concrete subclasses: `TPZSkylineStructMatrix<STATE>` (symmetric), `TPZSkylineNSymStructMatrix<STATE>` (non-symmetric), `TPZSpStructMatrix<STATE>` (general sparse), or `TPZSSpStructMatrix<STATE>` (symmetric sparse).",
    ],
    "TPZVTKGeoMesh": [
        "Exports a `TPZGeoMesh *` (geometric mesh) to VTK: `std::ofstream out(\"gmesh.vtk\"); TPZVTKGeoMesh::PrintGMeshVTK(gmesh, out, true);`.",
        "NEVER pass a `TPZGeoMesh *` to `TPZVTKGenerator` (`TPZVTKGenerator` is only for `TPZCompMesh *` solutions).",
    ],
    "TPZStepSolver": [
        "For iterative solvers (`SetCG`, `SetGMRES`, `SetBiCGStab`), NEVER pass the solver instance itself as its own preconditioner (e.g. `step.SetGMRES(..., step, ...)` causes infinite recursion!). Always create a separate preconditioner object first: `TPZStepSolver<STATE> precond; precond.SetJacobi(1, 0.0, 0); TPZStepSolver<STATE> step; step.SetGMRES(1000, 30, precond, 1e-10, 0); an.SetSolver(step);`.",
    ],
    "TPZParFrontStructMatrix": [
        "`TPZParFrontStructMatrix<TFront, TVar = STATE, TPar = TPZStructMatrixOR<TVar>>` is a template class whose first template parameter `TFront` has NO default (`TPZParFrontStructMatrix strmat(cmesh);` fails to compile). Always specify the front matrix type explicitly, e.g. `#include \"TPZParFrontStructMatrix.h\"` + `#include \"TPZFrontSym.h\"` and `TPZParFrontStructMatrix<TPZFrontSym<STATE>> strmat(cmesh); strmat.SetNumThreads(4);` (or `TPZFrontNonSym<STATE>` from `\"TPZFrontNonSym.h\"` for non-symmetric systems).",
    ],
    "TPZAutoPointer": [
        "Reference-counted smart pointer (`#include \"tpzautopointer.h\"`) used in NeoPZ primarily for shared global matrices (`TPZAutoPointer<TPZMatrix<STATE>> mat = new TPZFMatrix<STATE>(3, 3, 0.0);`) and structural matrices/solvers. By contrast, materials (`new TPZMatPoisson<STATE>(id, dim)`) and boundary conditions (`TPZBndCondT<STATE> *bc = mat->CreateBC(mat, bcId, 0, val1, val2);`) passed to `cmesh->InsertMaterialObject(...)` are raw heap pointers whose sole ownership transfers directly to `TPZCompMesh` (the mesh deletes them in its destructor — NEVER allocate materials on the stack and NEVER wrap them in `TPZAutoPointer`). Keep illustrative snippets minimal (3-6 self-contained lines, NO `...` placeholders and NO mesh-generation boilerplate).",
    ],
}


def _include_curto(header_rel: str) -> str:
    partes = Path(header_rel).parts
    if len(partes) >= 3 and partes[0] == "Material":
        return "/".join(partes[1:])
    return Path(header_rel).name


# Classes com o nome declarado em mais de um header (collisions.json): o
# header da definicao real, conferido no fonte.
_HEADER_PREFERIDO = {
    "TPZCompEl": "Mesh/pzcompel.h",
}


def _resolver_header(nome: str, index: dict, collisions: dict):
    if nome in _HEADER_PREFERIDO:
        return _HEADER_PREFERIDO[nome]
    header_rel = index.get(nome)
    if header_rel is not None:
        return header_rel
    candidatos = [
        c for c in collisions.get(nome, [])
        if "needrefactor" not in Path(c).parts and "PerfTests" not in Path(c).parts
    ]
    if len(candidatos) == 1:
        return candidatos[0]
    return None


def gerar_card(nome: str, header_rel: str) -> str:
    header_path = NEOPZ_DIR / header_rel
    texto = header_path.read_text(encoding="utf-8", errors="replace")
    # remove comentários de bloco /** ... */ antes de quebrar em linhas
    texto = re.sub(r"/\*.*?\*/", "", texto, flags=re.DOTALL)
    linhas = texto.splitlines()
    decls = extrair_publicos(linhas, nome)
    inc = _include_curto(header_rel)

    out = [f"# {nome} — API card",
           "",
           f"Generated from `{header_rel}` — do not edit by hand.",
           "",
           f'Include: `"{inc}"` (in C++ code: `#include "{inc}"`)',
           "",
           "Public methods (exact declarations from the header):"]
    out += [f"- `{d}`" for d in decls] or ["- (nenhuma declaração pública encontrada)"]
    if nome in _NOTAS_CARDS:
        out += ["", "Does NOT exist (common mistakes):"]
        out += [f"- {nota}" for nota in _NOTAS_CARDS[nome]]
    return "\n".join(out) + "\n"


def main():
    args = sys.argv[1:]
    index = json.loads(HEADER_INDEX.read_text())
    collisions = json.loads(COLLISIONS_INDEX.read_text()) if COLLISIONS_INDEX.exists() else {}

    if args == ["--todas"]:
        metodos = json.loads(METHODS_INDEX.read_text())
        alvos = sorted(c for c in index if c in metodos)
        print(f"  --todas: {len(alvos)} classes com header + índice de métodos")
    elif args:
        alvos = args
    else:
        print(__doc__)
        sys.exit(1)

    SAIDA_DIR.mkdir(parents=True, exist_ok=True)
    escritos = 0
    for nome in alvos:
        header_rel = _resolver_header(nome, index, collisions)
        if header_rel is None:
            print(f"  ❌ {nome}: não está em {HEADER_INDEX}")
            continue
        if not (NEOPZ_DIR / header_rel).exists():
            print(f"  ❌ {nome}: header não encontrado: {NEOPZ_DIR / header_rel}")
            continue
        card = gerar_card(nome, header_rel)
        (SAIDA_DIR / f"{nome}.md").write_text(card, encoding="utf-8")
        escritos += 1
        print(f"  ✍️  {nome}.md  ({card.count(chr(10)) - 8} declarações, de {header_rel})")

    print(f"\n✅ {escritos} cards escritos em {SAIDA_DIR}/")
    print("   Rode `uv run indexer_wiki.py` para reindexar a wiki.")


if __name__ == "__main__":
    main()
