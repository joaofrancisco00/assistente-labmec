"""Conta o uso real do NeoPZ em projetos do LabMeC e compara com a cobertura do assistente.

Uso: python evals/uso_real/analisar_uso_real.py <pasta_com_clones> [saida.json]
So le os clones; nao copia trechos de codigo deles.
"""
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
WIKI = RAIZ / "wiki_neopz" / "wiki"
EXT = {".cpp", ".h", ".hpp", ".cc", ".cxx"}

# bibliotecas externas: (rotulo, regex no #include ou no CMake)
LIBS = {
    "MKL/Pardiso": r"mkl|pardiso",
    "MUMPS": r"mumps",
    "TBB": r"\btbb\b|tbb/",
    "OpenMP": r"omp\.h|openmp",
    "Boost": r"boost",
    "log4cxx": r"log4cxx",
    "Gmsh API": r"gmsh\.h",
    "nlohmann json": r"nlohmann|json\.hpp",
    "Eigen3": r"\beigen",
    "METIS": r"metis",
    "LAPACK/BLAS": r"lapack|cblas|openblas",
    "VTK (lib)": r"\bvtk[A-Z]\w*\.h|find_package\(\s*VTK",
    "HDF5": r"hdf5",
    "pybind11": r"pybind11",
    "Catch2": r"catch2|catch\.hpp",
    "SuiteSparse/UMFPACK": r"umfpack|suitesparse|cholmod",
    "PETSc": r"petsc",
    "CGAL": r"cgal",
    "SLEPc": r"slepc",
}

# padroes de uso: (rotulo, regex no codigo, receita/cobertura no assistente)
PADROES = {
    "material proprio (herda TPZMatBase)": (r"public\s+TPZMatBase\s*<", "custom-material-complete-recipe.md"),
    "material de espacos combinados (TPZMatCombinedSpacesT)": (r"TPZMatCombinedSpacesT", "multiphysics-material-complete-recipe.md"),
    "malha multifisica (TPZMultiphysicsCompMesh)": (r"TPZMultiphysicsCompMesh", "multiphysics-material-complete-recipe.md"),
    "formulacao mista H(div) (TPZHDivApproxCreator/HDiv)": (r"TPZHDivApproxCreator|HDivFamily|TPZCompElHDiv", "darcy-misto-hdivcreator-complete-recipe.md"),
    "H(curl)": (r"HCurl", "hcurl-projection-complete-recipe.md"),
    "laco de Newton": (r"[Nn]ewton|Residual\s*\(|AssembleResidual", "time-newton-loop-complete-recipe.md"),
    "laco no tempo": (r"\bdt\b|[Tt]ime[Ss]tep|fTimeStep|SetTimeStep", "time-newton-loop-complete-recipe.md"),
    "refinamento (TPZRefPatternTools/Divide)": (r"TPZRefPatternTools|->Divide\s*\(|UniformRefine|TPZCheckGeom", "refinement-refpattern-complete-recipe.md"),
    "leitura Gmsh (TPZGmshReader)": (r"TPZGmshReader", "gmsh-reader-complete-recipe.md"),
    "pos-processamento VTK (TPZVTKGenerator/DefineGraphMesh)": (r"TPZVTKGenerator|DefineGraphMesh|PostProcess\s*\(", "poisson2d-complete-recipe.md"),
    "convergencia com solucao analitica (TPZAnalyticSolution/PostProcessError)": (r"TPZAnalyticSolution|PostProcessError|ComputeError", "convergence-analytic-complete-recipe.md"),
    "condensacao estatica (TPZCondensedCompEl)": (r"TPZCondensedCompEl|TPZCompMeshTools::CreatedCondensedElements|CondenseElements", "concepts/static-condensation.md"),
    "hibridizacao": (r"[Hh]ybridiz", "concepts/hybridization.md"),
    "MHM / submalhas (TPZSubCompMesh)": (r"TPZSubCompMesh|MHM", "flow-mhm-hdivconstant.md"),
    "solver esparso (TPZSSpStructMatrix/TPZSpStructMatrix)": (r"TPZS?SpStructMatrix", "pardiso-sparse-solver-complete-recipe.md"),
    "solver iterativo (SetCG/SetGMRES/precondicionador)": (r"SetCG\s*\(|SetGMRES\s*\(|SetBiCGStab|SetJacobi\s*\(|Preconditioner", None),
    "problema de autovalores (TPZEigenAnalysis/Krylov)": (r"TPZEigenAnalysis|TPZKrylovEigenSolver|TPZLapackEigenSolver", "metis-lapack-eigen-complete-recipe.md"),
    "elementos de interface/DG (TPZInterfaceElement)": (r"TPZInterfaceElement|TPZMultiphysicsInterfaceElement", None),
    "fraturas/malha com fratura": (r"[Ff]racture|DFN", None),
    "geometria nao linear (blend/TPZGeoBlend/cilindro)": (r"TPZGeoBlend|TPZCylinderMap|TPZArc3D|TPZQuadSphere", None),
    "complexos (STATE=complex / CSTATE)": (r"CSTATE|std::complex", None),
    "serializacao (TPZPersistenceManager/Write)": (r"TPZPersistenceManager|TPZPersistentFile", "code/persistence.md"),
    "testes unitarios (Catch2)": (r"TEST_CASE\s*\(", None),
}

CMAKE_OPT = re.compile(r"\b(USING_[A-Z0-9_]+|PZ_USING_[A-Z0-9_]+|BUILD_[A-Z_]+|PZ_LOG)\b")
TPZ = re.compile(r"\bTPZ[A-Z]\w+")
INCLUDE = re.compile(r'#\s*include\s*[<"]([^>"]+)[>"]')


def fontes(projeto: Path):
    for p in projeto.rglob("*"):
        if p.suffix in EXT and ".git" not in p.parts and "build" not in p.parts:
            yield p


def analisar(pasta: Path) -> dict:
    projetos = sorted(p for p in pasta.iterdir() if p.is_dir())
    cls_occ, cls_proj = Counter(), defaultdict(set)
    libs_proj, padroes_proj, cmake_proj = defaultdict(set), defaultdict(set), defaultdict(set)
    linhas = {}
    for proj in projetos:
        n = 0
        texto_cmake = "\n".join(c.read_text(errors="ignore")
                                for c in proj.rglob("CMakeLists.txt") if ".git" not in c.parts)
        for op in CMAKE_OPT.findall(texto_cmake):
            cmake_proj[op].add(proj.name)
        incs = []
        for f in fontes(proj):
            t = f.read_text(errors="ignore")
            n += t.count("\n")
            incs += INCLUDE.findall(t)
            for c in TPZ.findall(t):
                cls_occ[c] += 1
                cls_proj[c].add(proj.name)
            for rot, (rx, _) in PADROES.items():
                if re.search(rx, t):
                    padroes_proj[rot].add(proj.name)
        alvo = "\n".join(incs) + "\n" + texto_cmake
        for rot, rx in LIBS.items():
            if re.search(rx, alvo, re.I):
                libs_proj[rot].add(proj.name)
        linhas[proj.name] = n

    # card = pagina propria da classe (classes/<Classe>.md ou code/<classe>.md, sem caixa)
    cards = {p.stem.lower() for p in (WIKI / "classes").glob("*.md")} | {p.stem.lower() for p in (WIKI / "code").glob("*.md")}
    texto_wiki = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in WIKI.rglob("*.md"))
    wl_file = RAIZ / "banco_chroma_develop" / "whitelist.txt"
    whitelist = set(wl_file.read_text(encoding="utf-8").split()) if wl_file.exists() else set()

    top = sorted(cls_proj, key=lambda c: (-len(cls_proj[c]), -cls_occ[c], c))[:50]
    tabela_cls = [{
        "classe": c, "projetos": len(cls_proj[c]), "ocorrencias": cls_occ[c],
        "card": c.lower() in cards,
        "na_wiki": re.search(rf"\b{re.escape(c)}\b", texto_wiki) is not None,
        "na_whitelist": c in whitelist,
    } for c in top]

    integradas = {"Gmsh API", "nlohmann json", "Eigen3", "METIS", "Catch2"}
    cobertas_wiki = integradas | {"MKL/Pardiso", "MUMPS", "LAPACK/BLAS", "TBB", "OpenMP", "log4cxx", "SuiteSparse/UMFPACK"}
    tabela_libs = [{"biblioteca": b, "projetos": sorted(libs_proj[b]),
                    "integracao_compilavel": b in integradas, "na_wiki": b in cobertas_wiki}
                   for b in sorted(libs_proj, key=lambda b: -len(libs_proj[b]))]
    tabela_pad = []
    for rot, (_, receita) in PADROES.items():
        if not padroes_proj[rot]:
            continue
        existe = receita is not None and any(WIKI.rglob(Path(receita).name))
        tabela_pad.append({"padrao": rot, "projetos": len(padroes_proj[rot]),
                           "receita": receita if existe else None})
    tabela_pad.sort(key=lambda r: -r["projetos"])
    return {
        "projetos": linhas,
        "classes_top50": tabela_cls,
        "bibliotecas": tabela_libs,
        "padroes": tabela_pad,
        "cmake": {k: sorted(v) for k, v in sorted(cmake_proj.items(), key=lambda kv: -len(kv[1]))},
    }


if __name__ == "__main__":
    r = analisar(Path(sys.argv[1]))
    saida = sys.argv[2] if len(sys.argv) > 2 else None
    txt = json.dumps(r, ensure_ascii=False, indent=1)
    if saida:
        Path(saida).write_text(txt, encoding="utf-8")
    t = r["classes_top50"]
    print("projetos:", r["projetos"])
    print(f"top50: card {sum(x['card'] for x in t)}  wiki {sum(x['na_wiki'] for x in t)}  whitelist {sum(x['na_whitelist'] for x in t)}")
    p = r["padroes"]
    print(f"padroes com receita: {sum(1 for x in p if x['receita'])}/{len(p)}")
