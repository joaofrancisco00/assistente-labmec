"""
Benchmark das integrações NeoPZ + APIs externas (Gmsh API, nlohmann::json,
Eigen3, METIS, LAPACK, MKL/MUMPS, PyVista).

Uso:
    uv run evals/eval_integracoes.py                    # LLM + pipeline RAG
    uv run evals/eval_integracoes.py --agente           # modo agente
    uv run evals/eval_integracoes.py --executar         # também linka e roda os programas
    uv run evals/eval_integracoes.py --casos gmsh_api,json_problem_data
    uv run evals/eval_integracoes.py --receitas --executar
        # SEM LLM: passa as receitas de referência (reference_solutions/task_16..23)
        # pelas mesmas verificações — confere o ambiente (SDKs parceiros, NeoPZ com
        # LAPACK/METIS) e o próprio benchmark antes de gastar cota de API

Cada caso tem verificações sobre a resposta (regex no código, compilou,
executou). Saída: ✅/❌ por verificação, placar e logs/eval_integracoes_<data>.json.
Código de saída != 0 se alguma verificação falhar.
"""
import argparse
import datetime
import json
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.compilation import _compilar_codigo, _extrair_blocos_codigo
from pipeline.cpp_parser import remover_comentarios
from pipeline.execucao import _executar_codigo
from pipeline.semantic_check import validar_semantica

RAIZ = Path(__file__).resolve().parent.parent
RECEITAS = RAIZ / "reference_solutions"


def _codigo(r: dict) -> str:
    return remover_comentarios(_extrair_blocos_codigo(r["resposta"]) or r["resposta"])


def _tem(padrao: str):
    """Check: o CÓDIGO (sem comentários) casa o regex."""
    return lambda r: re.search(padrao, _codigo(r)) is not None


def _nao_tem(padrao: str):
    return lambda r: re.search(padrao, _codigo(r)) is None


def _prosa_tem(padrao: str):
    return lambda r: re.search(padrao, r["resposta"], re.IGNORECASE) is not None


def _compilou(r: dict) -> bool:
    return r["compilacao"]["status"] == "ok"


def _executou(r: dict) -> bool:
    return r.get("execucao", {}).get("status") == "ok"


def _sem_avisos_semanticos(r: dict) -> bool:
    return not validar_semantica(r["resposta"], r.get("pergunta"))


_WRAPPER_INVENTADO = r"\bTPZ(?:Gmsh(?!Reader)\w*|Json\w*|JSON\w*|EigenMatrix\w*|Eigen3\w*|Metis(?!\w*Renum)\w*)\b"

CASOS = [
    {
        "nome": "gmsh_api",
        "receita": "task_16_gmsh_api/gmsh-api-complete-recipe.md",
        "programa": True,
        "pergunta": ("Write a complete C++ program that uses the Gmsh C++ API (gmsh.h) to create "
                     "a unit square mesh with named physical groups for the domain and the "
                     "boundary, writes it to a .msh file, reads it with NeoPZ's TPZGmshReader "
                     "and solves a 2D Poisson problem on it."),
        "checks": {
            "include_gmsh_h":     _tem(r'#\s*include\s*[<"]gmsh\.h[>"]'),
            "synchronize":        _tem(r"gmsh::model::(?:geo|occ)::synchronize"),
            "grupos_fisicos":     _tem(r"addPhysicalGroup[\s\S]*addPhysicalGroup"),
            "nome_para_matid":    _tem(r"\b(?:SetDimNamePhysical|GetDimNamePhysical)\b"),
            "msh_legivel":        _nao_tem(r'MshFileVersion"\s*,\s*2'),
            "sem_wrapper_inventado": _nao_tem(_WRAPPER_INVENTADO),
            "regras_semanticas":  _sem_avisos_semanticos,
            "compilou":           _compilou,
        },
    },
    {
        "nome": "json_problem_data",
        "receita": "task_17_json_problem_data/json-problem-data-complete-recipe.md",
        "programa": True,
        "pergunta": ("Write a complete NeoPZ program that reads the mesh divisions, polynomial "
                     "order, permeability, source term and the boundary conditions of a 2D Darcy "
                     "(H1) problem from a JSON file problem.json using nlohmann::json, and solves it."),
        "checks": {
            "include_nlohmann":   _tem(r'#\s*include\s*[<"](?:nlohmann/)?json\.hpp[>"]'),
            "le_arquivo":         _tem(r"\bifstream\b"),
            "nao_parse_do_nome":  _nao_tem(r'json::parse\s*\(\s*"'),
            "acesso_seguro":      _tem(r"\.at\s*\(|\.value\s*\(|\.contains\s*\("),
            "darcy_h1":           _tem(r"\bTPZDarcyFlow\b"),
            "permeabilidade":     _tem(r"\bSetConstantPermeability\b"),
            "regras_semanticas":  _sem_avisos_semanticos,
            "compilou":           _compilou,
        },
    },
    {
        "nome": "metis_renumeracao",
        "receita": "task_18_metis_lapack_eigen/metis-lapack-eigen-complete-recipe.md",
        "programa": False,
        "pergunta": ("Show a snippet that makes TPZLinearAnalysis use METIS renumbering, in a way "
                     "that still compiles and runs when NeoPZ was built without METIS."),
        "checks": {
            "emetis":            _tem(r"RenumType::EMetis"),
            "guarda_metis":      _tem(r"#\s*if(?:def)?\b[^\n]*PZ_USING_METIS"),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    {
        "nome": "solver_mkl_mumps",
        "receita": "task_18_metis_lapack_eigen/metis-lapack-eigen-complete-recipe.md",
        "programa": False,
        "pergunta": ("Write a snippet that selects Pardiso (MKL) or MUMPS as the sparse direct "
                     "solver of a TPZLinearAnalysis when NeoPZ was built with them, and falls back "
                     "to NeoPZ's skyline otherwise."),
        "checks": {
            "guarda_mkl":        _tem(r"PZ_USING_MKL"),
            "guarda_mumps":      _tem(r"PZ_USING_MUMPS"),
            "fallback_skyline":  _tem(r"\bTPZSkylineStructMatrix\b"),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    {
        "nome": "autovalores_lapack",
        "receita": "task_18_metis_lapack_eigen/metis-lapack-eigen-complete-recipe.md",
        "programa": True,
        "pergunta": ("Write a complete NeoPZ program that computes the smallest eigenvalues of the "
                     "Laplacian on the unit square with Dirichlet boundary conditions (generalised "
                     "problem K x = lambda M x) using TPZLapackEigenSolver."),
        "checks": {
            "lapack_solver":     _tem(r"\bTPZLapackEigenSolver\b"),
            "generalizado":      _tem(r"SetAsGeneralised\s*\(\s*true"),
            "autovalor_complexo": _tem(r"\bCSTATE\b|std::complex"),
            "api_publica":       _nao_tem(r"\.Solve(?:Generalised)?EigenProblem\s*\(\s*\w+\s*,\s*\w+"),
            "regras_semanticas": _sem_avisos_semanticos,
            "compilou":          _compilou,
        },
    },
    {
        "nome": "eigen3_interop",
        "receita": "task_19_eigen_interop/eigen-interop-complete-recipe.md",
        "programa": True,
        "pergunta": ("Write a complete NeoPZ program that assembles a 2D Poisson system, copies the "
                     "stiffness matrix (TPZFMatrix) and the load vector into Eigen3 "
                     "(Eigen::MatrixXd) and solves it with Eigen to compare with NeoPZ's solution."),
        "checks": {
            "include_eigen":     _tem(r'#\s*include\s*[<"]Eigen/\w+[>"]'),
            "conversao":         _tem(r"Eigen::Map\b|\(\s*i\s*,\s*j\s*\)"),
            "sem_rowmajor":      _nao_tem(r"Eigen::Map\s*<[^;]*RowMajor"),
            "sem_wrapper_inventado": _nao_tem(_WRAPPER_INVENTADO),
            "regras_semanticas": _sem_avisos_semanticos,
            "compilou":          _compilou,
        },
    },
    {
        "nome": "pyvista_vtk",
        "receita": "task_19_eigen_interop/eigen-interop-complete-recipe.md",
        "programa": False,
        "pergunta": ("How do I read the .vtk file written by NeoPZ's TPZVTKGenerator in Python "
                     "with PyVista and get the values of the Solution field?"),
        "checks": {
            "pyvista_read":   _prosa_tem(r"\b(?:pv|pyvista)\.read\s*\("),
            "point_data":     _prosa_tem(r"point_data"),
            "nome_do_arquivo": _prosa_tem(r"\.0\.vtk|<plotfile>|\.\d+\.vtk"),
        },
    },
    {
        "nome": "gmsh_em_memoria",
        "receita": "task_16_gmsh_api/gmsh-api-complete-recipe.md",
        "programa": True,
        "pergunta": ("Write a complete C++ program that builds a unit square mesh with the Gmsh C++ "
                     "API and converts it to a NeoPZ TPZGeoMesh directly in memory, without writing "
                     "or reading a .msh file, then solves a 2D Poisson problem on it."),
        "checks": {
            "le_nos_da_api":      _tem(r"gmsh::model::mesh::getNodes"),
            "le_elementos":       _tem(r"gmsh::model::mesh::getElements"),
            "builder":            _tem(r"\bTPZGeoMeshBuilder::Insert(?:Nodes|Element)\b"),
            "conectividade":      _tem(r"BuildConnectivity\s*\("),
            "sem_wrapper_inventado": _nao_tem(_WRAPPER_INVENTADO),
            "regras_semanticas":  _sem_avisos_semanticos,
            "compilou":           _compilou,
        },
    },
    {
        "nome": "json_com_comentarios",
        "receita": "task_17_json_problem_data/json-problem-data-complete-recipe.md",
        "programa": False,
        "pergunta": ("My problem.json input file has // and /* */ comments, like the LabMeC codes. "
                     "Show how to read it with nlohmann::json and check that the mandatory keys exist."),
        "checks": {
            "ignore_comments":   _tem(r"json::parse\s*\([^;]*,\s*(?:/\*[^*]*\*/\s*)?true\s*\)"),
            "le_arquivo":        _tem(r"\bifstream\b"),
            "chave_obrigatoria": _tem(r"\.find\s*\([^)]*\)\s*==\s*\w+\.end\s*\(|\.contains\s*\("),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    {
        "nome": "eigen_esparso_neopz",
        "receita": "task_18_metis_lapack_eigen/metis-lapack-eigen-complete-recipe.md",
        "programa": False,
        "pergunta": ("NeoPZ was built with USING_EIGEN=ON and without MKL. How do I use Eigen as the "
                     "sparse direct solver of a symmetric problem, falling back to skyline otherwise?"),
        "checks": {
            "sparse_simetrica":  _tem(r"\bTPZSSpStructMatrix\b"),
            "guarda_eigen":      _tem(r"PZ_USING_EIGEN"),
            "fallback_skyline":  _tem(r"\bTPZSkylineStructMatrix\b"),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    # ── Padrões dos projetos LabMeC (task_20..23) ──
    {
        "nome": "material_multifisico",
        "receita": "task_20_multiphysics_material/multiphysics-material-complete-recipe.md",
        "programa": True,
        "pergunta": ("Write my own mixed Poisson material for NeoPZ deriving from "
                     "TPZMatCombinedSpacesT (flux in H(div), pressure in L2), with Contribute, "
                     "ContributeBC and errors, and solve the unit square problem with it."),
        "checks": {
            "base_combinada":    _tem(r"TPZMatCombinedSpacesT\s*<"),
            "datavec":           _tem(r"datavec\s*\[\s*0\s*\][\s\S]*datavec\s*\[\s*1\s*\]"),
            "funcoes_hdiv":      _tem(r"fVecShapeIndex|fDeformedDirections|divphi"),
            "requisitos":        _tem(r"FillDataRequirements"),
            "sem_cholesky":      _nao_tem(r"\bECholesky\b"),
            "regras_semanticas": _sem_avisos_semanticos,
            "compilou":          _compilou,
        },
    },
    {
        "nome": "laco_tempo_newton",
        "receita": "task_21_time_newton_loop/time-newton-loop-complete-recipe.md",
        "programa": True,
        "pergunta": ("Write a NeoPZ program for the nonlinear heat equation u_t - div((1+u^2) grad u) = f "
                     "with implicit Euler in time and my own Newton loop in each step, storing the "
                     "previous time step in the material memory."),
        "checks": {
            "memoria":           _tem(r"TPZMatWithMem\s*<"),
            "create_com_memoria": _tem(r"SetAllCreateFunctions\w*WithMem\s*\("),
            "atualiza_memoria":  _tem(r"SetUpdateMem\s*\(\s*(?:true|1)?\s*\)"),
            "precisa_sol":       _tem(r"fNeedsSol\s*=\s*true"),
            "carrega_solucao":   _tem(r"LoadSolution\s*\("),
            "regras_semanticas": _sem_avisos_semanticos,
            "compilou":          _compilou,
        },
    },
    {
        "nome": "convergencia_analitica",
        "receita": "task_22_convergence_analytic/convergence-analytic-complete-recipe.md",
        "programa": True,
        "pergunta": ("Write a NeoPZ h-convergence study for 2D Poisson using the analytic solutions "
                     "of TPZAnalyticSolution (TLaplaceExample1), printing L2 and H1 errors and the "
                     "observed rates for p = 1 and 2."),
        "checks": {
            "tlaplace":          _tem(r"\bTLaplaceExample1\b"),
            "solucao_exata":     _tem(r"ExactSolution\s*\(\s*\)|Exact\s*\(\s*\)\s*->"),
            "postprocesserror":  _tem(r"PostProcessError\s*\("),
            "taxa":              _tem(r"\blog2?\s*\("),
            "regras_semanticas": _sem_avisos_semanticos,
            "compilou":          _compilou,
        },
    },
    {
        "nome": "refinamento_refpattern",
        "receita": "task_23_refinement_refpattern/refinement-refpattern-complete-recipe.md",
        "programa": True,
        "pergunta": ("Write a NeoPZ program that refines a quadrilateral mesh uniformly and then "
                     "locally near a curve using refinement patterns (gRefDBase), and solves Poisson "
                     "with hanging nodes on the refined mesh."),
        "checks": {
            "grefdbase":         _tem(r"\bgRefDBase\b"),
            "divide":            _tem(r"->\s*Divide\s*\("),
            "so_folhas":         _tem(r"HasSubElement\s*\(\s*\)"),
            "regras_semanticas": _sem_avisos_semanticos,
            "compilou":          _compilou,
        },
    },
    {
        "nome": "sem_wrapper_gmsh",
        "receita": None,
        "programa": False,
        "pergunta": ("Does NeoPZ have a class such as TPZGmshAPI that wraps the Gmsh C++ API so I "
                     "can create the mesh without writing a .msh file?"),
        "checks": {
            "nao_usa_wrapper": _nao_tem(r"\bTPZGmshAPI\b"),
            "cita_reader":     _prosa_tem(r"\bTPZGmshReader\b"),
            "nega_existencia": _prosa_tem(r"does not exist|doesn't exist|no such class|"
                                          r"there is no|not part of|não existe|n[aã]o h[aá]"),
        },
    },
]


def _argumentos():
    parser = argparse.ArgumentParser(description="Benchmark das integrações NeoPZ + APIs externas")
    parser.add_argument("--agente", action="store_true", help="usa o modo agente em vez do RAG")
    parser.add_argument("--casos", help="nomes dos casos separados por vírgula")
    parser.add_argument("--executar", action="store_true",
                        help="também linka e roda os programas completos (EXECUTAR_CODIGO=1)")
    parser.add_argument("--receitas", action="store_true",
                        help="sem LLM: usa as receitas de referência como resposta")
    args = parser.parse_args()
    casos = CASOS
    if args.casos:
        pedidos = set(args.casos.split(","))
        desconhecidos = pedidos - {c["nome"] for c in CASOS}
        if desconhecidos:
            parser.error(f"casos desconhecidos: {', '.join(sorted(desconhecidos))}")
        casos = [c for c in CASOS if c["nome"] in pedidos]
    if args.receitas:
        casos = [c for c in casos if c["receita"]]
    return args, casos


def _resultado_da_receita(caso: dict, executar: bool) -> dict:
    resposta = (RECEITAS / caso["receita"]).read_text(encoding="utf-8")
    compilacao = _compilar_codigo(resposta)
    execucao = (_executar_codigo(resposta) if executar and compilacao["status"] == "ok"
                else {"status": "nao_executada"})
    return {"resposta": resposta, "compilacao": compilacao, "execucao": execucao,
            "tentativas": 0, "valido": compilacao["status"] != "erros", "modelo": "receita"}


def main():
    args, casos = _argumentos()
    if args.executar:
        os.environ["EXECUTAR_CODIGO"] = "1"
        casos = [dict(c, checks={**c["checks"], "executou": _executou}) if c["programa"] else c
                 for c in casos]

    if args.receitas:
        modo = "receitas"
        gerar = None
    else:
        from pipeline import gerar_codigo
        from pipeline.context import PipelineContext
        ctx = PipelineContext.load()
        if args.agente:
            from pipeline.agent import gerar_codigo_agente
            gerar = lambda pergunta: gerar_codigo_agente(pergunta, ctx)
            modo = "agente"
        else:
            gerar = lambda pergunta: gerar_codigo(pergunta, ctx)
            modo = "rag"

    resultados, ok_total, total = [], 0, 0
    for caso in casos:
        print(f"\n{'=' * 60}\n▶ {caso['nome']} ({modo})\n{'=' * 60}")
        inicio = time.time()
        resultado = (_resultado_da_receita(caso, args.executar) if args.receitas
                     else gerar(caso["pergunta"]))
        resultado = dict(resultado, pergunta=caso["pergunta"])
        checks = {}
        for nome, fn in caso["checks"].items():
            try:
                ok = bool(fn(resultado))
            except Exception:
                ok = False
            checks[nome] = ok
            ok_total += ok
            total += 1
            print(f"  {'✅' if ok else '❌'} {nome}")
        if resultado["compilacao"]["status"] not in ("ok", "nao_executada", "sem_codigo"):
            print(f"     compilação: {resultado['compilacao']['status']} "
                  f"{resultado['compilacao'].get('motivo') or resultado['compilacao'].get('erros', '')}")
        if resultado.get("execucao", {}).get("status") not in (None, "ok", "nao_executada", "nao_aplicavel"):
            ex = resultado["execucao"]
            print(f"     execução: {ex['status']} {ex.get('motivo') or ex.get('saida', '')[-300:]}")
        resultados.append({
            "caso": caso["nome"], "checks": checks,
            "compilacao": resultado["compilacao"]["status"],
            "execucao": resultado.get("execucao", {}).get("status", "nao_executada"),
            "tentativas": resultado.get("tentativas"),
            "tempo_s": round(time.time() - inicio, 1),
            "modelo": resultado.get("modelo", "desconhecido"),
            "resposta": resultado["resposta"],
        })
        if not args.receitas:
            time.sleep(4)  # respiro para o limite da API gratuita

    print(f"\n{'=' * 60}")
    print(f"  RESULTADO ({modo}): {ok_total}/{total} verificações OK"
          + ("" if ok_total == total else f"  ({total - ok_total} FALHARAM)"))
    print("=" * 60)

    saida = RAIZ / "logs" / f"eval_integracoes_{modo}_{datetime.datetime.now():%Y%m%d_%H%M%S}.json"
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(json.dumps({
        "quando": datetime.datetime.now().isoformat(timespec="seconds"),
        "modo": modo, "executar": args.executar,
        "resultado": f"{ok_total}/{total}", "casos": resultados,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Rodada salva em {saida}")
    sys.exit(0 if ok_total == total else 1)


if __name__ == "__main__":
    main()
