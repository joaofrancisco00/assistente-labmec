"""
Benchmark das integrações NeoPZ + APIs externas (Gmsh API, nlohmann::json,
Eigen3, METIS, LAPACK, MKL/MUMPS, PyVista).

Uso:
    uv run evals/eval_integracoes.py                    # LLM + pipeline RAG
    uv run evals/eval_integracoes.py --agente           # modo agente
    uv run evals/eval_integracoes.py --executar         # também linka e roda os programas
    uv run evals/eval_integracoes.py --casos gmsh_api,json_problem_data
    uv run evals/eval_integracoes.py --tipo teoria         # só perguntas teóricas (ou --tipo codigo)
    uv run evals/eval_integracoes.py --conjunto validacao  # 29 perguntas novas (casos_validacao.py)
    uv run evals/eval_integracoes.py --conjunto reserva    # 30 inéditas guardadas (casos_reserva.py)
    uv run evals/eval_integracoes.py --conjunto integracao_ineditas  # 10 inéditas de outras bibliotecas
    uv run evals/eval_integracoes.py --conjunto uso_real  # 10 do uso real no LabMeC
    uv run evals/eval_integracoes.py --conjunto suposicoes  # pedidos vagos de simulacao
    uv run evals/eval_integracoes.py --conjunto ineditas2   # 30 ineditas da etapa C (casos_ineditas_2.py)
    uv run evals/eval_integracoes.py --conjunto parafrase   # 15 de desenvolvimento reescritas (memoria)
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
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.compilation import _compilar_codigo
from pipeline.execucao import _executar_codigo

sys.path.insert(0, str(Path(__file__).resolve().parent))
from checks_eval import (  # noqa: E402
    _sem_suposicoes_desnecessarias,
    _suposicoes_explicitas,
    _codigo_nao_tem, _compilou, _executou, _nao_tem, _prosa_tem,
    _sem_avisos_semanticos, _tem,
)

RAIZ = Path(__file__).resolve().parent.parent
RECEITAS = RAIZ / "reference_solutions"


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
        "tipo": "teoria",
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
        "nome": "t_eigen_no_neopz",
        "tipo": "teoria",
        "receita": "../wiki_neopz/wiki/code/external-libraries.md",
        "programa": False,
        "pergunta": ('Does NeoPZ itself integrate with the Eigen library? Which CMake option enables it and which NeoPZ classes use Eigen?'),
        "checks": {
            "using_eigen": _prosa_tem(r"USING_EIGEN"),
            "classe_ponte": _prosa_tem(r"TPZEigenSparseMatrix"),
            "struct_matrix": _prosa_tem(r"TPZSSpStructMatrix"),
        },
    },
    {
        "nome": "t_eigen_nao_simetrica",
        "tipo": "teoria",
        "receita": "task_18_metis_lapack_eigen/metis-lapack-eigen-complete-recipe.md",
        "programa": False,
        "pergunta": ('NeoPZ was built with USING_EIGEN=ON and no MKL. Can I use TPZSpStructMatrix (non-symmetric sparse) with Eigen? Why?'),
        "checks": {
            "simetrica": _prosa_tem(r"symmetric|TPZSYsmpMatrix"),
            "precisa_mkl": _prosa_tem(r"\bMKL\b"),
            "alternativa": _prosa_tem(r"TPZSSpStructMatrix|MUMPS|skyline"),
        },
    },
    {
        "nome": "t_json_comentarios",
        "tipo": "teoria",
        "receita": "task_17_json_problem_data/json-problem-data-complete-recipe.md",
        "programa": False,
        "pergunta": ('Can nlohmann::json read an input file that contains // and /* */ comments? How?'),
        "checks": {
            "ignore_comments": _prosa_tem(r"ignore_comments|true\s*,\s*true"),
            "parse": _prosa_tem(r"json::parse"),
        },
    },
    {
        "nome": "t_gmsh_memoria",
        "tipo": "teoria",
        "receita": "task_16_gmsh_api/gmsh-api-complete-recipe.md",
        "programa": False,
        "pergunta": ('How can I convert a mesh generated with the Gmsh C++ API into a NeoPZ TPZGeoMesh without writing a .msh file?'),
        "checks": {
            "builder": _prosa_tem(r"TPZGeoMeshBuilder"),
            "getnodes": _prosa_tem(r"getNodes"),
            "conectividade": _prosa_tem(r"BuildConnectivity"),
        },
    },
    {
        "nome": "t_datavec_hdiv",
        "tipo": "teoria",
        "receita": "task_20_multiphysics_material/multiphysics-material-complete-recipe.md",
        "programa": False,
        "pergunta": ('In a custom NeoPZ material derived from TPZMatCombinedSpacesT for mixed Darcy, what is datavec and how are the H(div) shape functions obtained from it?'),
        "checks": {
            "datavec": _prosa_tem(r"datavec\s*\[\s*0\s*\]"),
            "vecshape": _prosa_tem(r"fVecShapeIndex"),
            "direcoes": _prosa_tem(r"fDeformedDirections"),
        },
    },
    {
        "nome": "t_solver_misto",
        "tipo": "teoria",
        "receita": "task_20_multiphysics_material/multiphysics-material-complete-recipe.md",
        "programa": False,
        "pergunta": ('Which direct solver should I use for a mixed (flux-pressure) NeoPZ problem and why not Cholesky?'),
        "checks": {
            "ldlt": _prosa_tem(r"ELDLt|LDL"),
            "indefinido": _prosa_tem(r"indefinite|saddle"),
        },
    },
    {
        "nome": "t_newton_incremento",
        "tipo": "teoria",
        "receita": "task_21_time_newton_loop/time-newton-loop-complete-recipe.md",
        "programa": False,
        "pergunta": ('In a hand-written Newton loop with TPZLinearAnalysis, what does an.Solution() hold after an.Solve(), and how do I update the mesh solution?'),
        "checks": {
            "incremento": _prosa_tem(r"increment|delta|δu"),
            "loadsolution": _prosa_tem(r"LoadSolution"),
        },
    },
    {
        "nome": "t_memoria_tempo",
        "tipo": "teoria",
        "receita": "task_21_time_newton_loop/time-newton-loop-complete-recipe.md",
        "programa": False,
        "pergunta": ('How do I keep the previous time step value at each integration point in a NeoPZ material?'),
        "checks": {
            "matwithmem": _prosa_tem(r"TPZMatWithMem"),
            "create_mem": _prosa_tem(r"SetAllCreateFunctionsContinuousWithMem"),
            "update": _prosa_tem(r"SetUpdateMem"),
        },
    },
    {
        "nome": "t_skyline_nsym_newton",
        "tipo": "teoria",
        "receita": "../wiki_neopz/wiki/code/utilities.md",
        "programa": False,
        "pergunta": ('My Newton loop with TPZSkylineNSymStructMatrix and ELU diverges to nan from the second iteration on, although the first step is fine. What is wrong?'),
        "checks": {
            "fatoracao": _prosa_tem(r"decompos|factori[sz]"),
            "correcao": _prosa_tem(r"SetIsDecomposed|ENoDecompose"),
        },
    },
    {
        "nome": "t_erros_poisson",
        "tipo": "teoria",
        "receita": "task_22_convergence_analytic/convergence-analytic-complete-recipe.md",
        "programa": False,
        "pergunta": ('Which error norms does TPZMatPoisson return from PostProcessError and in which order?'),
        "checks": {
            "h1": _prosa_tem(r"\bH1\b"),
            "l2": _prosa_tem(r"\bL2\b"),
            "semi": _prosa_tem(r"semi"),
        },
    },
    {
        "nome": "t_sign_convention",
        "tipo": "teoria",
        "receita": "task_22_convergence_analytic/convergence-analytic-complete-recipe.md",
        "programa": False,
        "pergunta": ('What is fSignConvention in TPZAnalyticSolution / TLaplaceExample1 and when must I change it?'),
        "checks": {
            "sinal": _prosa_tem(r"sign"),
            "forcing": _prosa_tem(r"forc"),
        },
    },
    {
        "nome": "t_refpattern",
        "tipo": "teoria",
        "receita": "task_23_refinement_refpattern/refinement-refpattern-complete-recipe.md",
        "programa": False,
        "pergunta": ('Do I need to initialize refinement patterns before calling TPZGeoEl::Divide in NeoPZ?'),
        "checks": {
            "grefdbase": _prosa_tem(r"gRefDBase"),
            "init": _prosa_tem(r"InitializeUniformRefPattern|InitializeAllUniformRefPatterns"),
        },
    },
    {
        "nome": "t_nos_pendentes",
        "tipo": "teoria",
        "receita": "task_23_refinement_refpattern/refinement-refpattern-complete-recipe.md",
        "programa": False,
        "pergunta": ('After local refinement, do I have to handle hanging nodes myself in an H1 NeoPZ computational mesh?'),
        "checks": {
            "automatico": _prosa_tem(r"automatic"),
            "restricao": _prosa_tem(r"constraint|RestrainSide"),
        },
    },
    {
        "nome": "t_logger",
        "tipo": "teoria",
        "receita": "../wiki_neopz/wiki/code/utilities.md",
        "programa": False,
        "pergunta": ('When is TPZLogger available in NeoPZ and how should I write logging code so it compiles on any build?'),
        "checks": {
            "pz_log": _prosa_tem(r"PZ_LOG"),
            "log4cxx": _prosa_tem(r"LOG4CXX"),
            "enabled": _prosa_tem(r"isDebugEnabled|isInfoEnabled"),
        },
    },
    {
        "nome": "t_fnmatrix",
        "tipo": "teoria",
        "receita": "../wiki_neopz/wiki/code/utilities.md",
        "programa": False,
        "pergunta": ('What is TPZFNMatrix and why do NeoPZ materials use it inside Contribute?'),
        "checks": {
            "heap": _prosa_tem(r"heap|stack|buffer|new\b"),
            "tpzfmatrix": _prosa_tem(r"TPZFMatrix"),
        },
    },
    {
        "nome": "t_timer",
        "tipo": "teoria",
        "receita": "../wiki_neopz/wiki/code/utilities.md",
        "programa": False,
        "pergunta": ('How do I measure the time of the assembly and solve steps in a NeoPZ program?'),
        "checks": {
            "timer": _prosa_tem(r"TPZSimpleTimer"),
            "ms": _prosa_tem(r"ReturnTimeDouble|ms\b|millisecond"),
        },
    },
    {
        "nome": "c_logger_portatil",
        "tipo": "codigo",
        "receita": "../wiki_neopz/wiki/code/utilities.md",
        "programa": False,
        "pergunta": ("Show how to add debug logging with TPZLogger inside a NeoPZ function so that the "
                     "code compiles both with and without log4cxx."),
        "checks": {
            "guarda":            _tem(r"#\s*ifdef\s+PZ_LOG"),
            "enabled":           _tem(r"isDebugEnabled\s*\("),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    {
        "nome": "c_timer",
        "tipo": "codigo",
        "receita": "task_22_convergence_analytic/convergence-analytic-complete-recipe.md",
        "programa": False,
        "pergunta": ("Show how to time each refinement level of a NeoPZ convergence study with "
                     "TPZSimpleTimer and print the time in milliseconds."),
        "checks": {
            "timer":             _tem(r"TPZSimpleTimer\s+\w+"),
            "ms":                _tem(r"ReturnTimeDouble\s*\("),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    {
        "nome": "sem_wrapper_gmsh",
        "tipo": "teoria",
        "receita": None,
        "programa": False,
        "pergunta": ("Does NeoPZ have a class such as TPZGmshAPI that wraps the Gmsh C++ API so I "
                     "can create the mesh without writing a .msh file?"),
        "checks": {
            "nao_usa_wrapper": _codigo_nao_tem(r"\bTPZGmshAPI\b"),
            "cita_reader":     _prosa_tem(r"\bTPZGmshReader\b"),
            "nega_existencia": _prosa_tem(r"do(?:es)? not exist|do(?:es)?n't exist|no such class|"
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
    parser.add_argument("--tipo", choices=("teoria", "codigo"),
                        help="só perguntas teóricas ou só de código")
    parser.add_argument("--receitas", action="store_true",
                        help="sem LLM: usa as receitas de referência como resposta")
    parser.add_argument("--conjunto", choices=("integracoes", "validacao", "todos", "reserva", "integracao_ineditas", "uso_real", "suposicoes", "ineditas2", "parafrase"),
                        default="integracoes",
                        help="integracoes: as 33 perguntas usadas no ajuste; validacao: perguntas "
                             "novas que o assistente nunca viu (evals/casos_validacao.py)")
    args = parser.parse_args()
    from casos_integracao_ineditas import CASOS_INTEGRACAO_INEDITAS
    from casos_uso_real import CASOS_USO_REAL
    from casos_suposicoes import CASOS_SUPOSICOES
    from casos_ineditas_2 import CASOS_INEDITAS_2
    from casos_reserva import CASOS_RESERVA
    from casos_validacao import CASOS_VALIDACAO
    from casos_parafrase import casos_parafrase
    casos = {"integracoes": CASOS, "validacao": CASOS_VALIDACAO,
             "todos": CASOS + CASOS_VALIDACAO, "reserva": CASOS_RESERVA,
             "integracao_ineditas": CASOS_INTEGRACAO_INEDITAS,
             "uso_real": CASOS_USO_REAL,
             "suposicoes": CASOS_SUPOSICOES,
             "ineditas2": CASOS_INEDITAS_2,
             "parafrase": casos_parafrase(CASOS)}[args.conjunto]
    if args.casos:
        pedidos = set(args.casos.split(","))
        desconhecidos = pedidos - {c["nome"] for c in casos}
        if desconhecidos:
            parser.error(f"casos desconhecidos: {', '.join(sorted(desconhecidos))}")
        casos = [c for c in casos if c["nome"] in pedidos]
    if args.tipo:
        casos = [c for c in casos if c.get("tipo", "codigo") == args.tipo]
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
    # Todo programa completo: secao "Assumptions" so quando a pergunta e um
    # pedido vago de simulacao (e nunca quando ja trouxe os valores)
    casos = [dict(c, checks={"suposicoes": _suposicoes_explicitas,
                             "sem_suposicoes_extras": _sem_suposicoes_desnecessarias,
                             **c["checks"]}) if c["programa"] else c
             for c in casos]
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
        try:
            resultado = (_resultado_da_receita(caso, args.executar) if args.receitas
                         else gerar(caso["pergunta"]))
        except Exception as e:
            # Rodada 8: um timeout de rede derrubou a reserva inteira na
            # pergunta 23, sem salvar nada. O caso conta como falho e segue.
            print(f"  💥 Erro no caso ({type(e).__name__}: {str(e)[:200]})")
            resultado = {"resposta": "", "compilacao": {"status": "erro_api"},
                         "execucao": {"status": "nao_executada"}, "tentativas": None,
                         "erro": f"{type(e).__name__}: {str(e)[:200]}"}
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
            "consulta_busca": resultado.get("consulta_busca"),
            "consultas": resultado.get("consultas"),
            "consultas_detalhe": resultado.get("consultas_detalhe", []),
            "memoria_usada": resultado.get("memoria_usada", []),
            **({"erro": resultado["erro"]} if resultado.get("erro") else {}),
        })
        if not args.receitas:
            time.sleep(4)  # respiro para o limite da API gratuita

    print(f"\n{'=' * 60}")
    print(f"  RESULTADO ({modo}): {ok_total}/{total} verificações OK"
          + ("" if ok_total == total else f"  ({total - ok_total} FALHARAM)"))
    print("=" * 60)

    saida = RAIZ / "logs" / (f"eval_integracoes_{args.conjunto}_{modo}_"
                             f"{datetime.datetime.now():%Y%m%d_%H%M%S}.json")
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(json.dumps({
        "quando": datetime.datetime.now().isoformat(timespec="seconds"),
        "modo": modo, "conjunto": args.conjunto, "executar": args.executar,
        "resultado": f"{ok_total}/{total}", "casos": resultados,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Rodada salva em {saida}")
    sys.exit(0 if ok_total == total else 1)


if __name__ == "__main__":
    main()
