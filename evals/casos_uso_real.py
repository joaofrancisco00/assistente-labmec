"""
Conjunto USO_REAL: 10 perguntas inspiradas no codigo real de projetos de
pesquisa do LabMeC que usam o NeoPZ (Biot, Vugs, subFlow, wgma,
mixed-hybrid-stokes, Iterative-Saddle_Point, ErrorEstimation,
divfreebubbles, DiffusionAdvection, phase-field; analise em
evals/curadoria/uso_real.md).

Cada pergunta parte de um padrao que aparece nesses projetos e que a wiki
cobre pouco ou nada (materiais nulos e multiplicadores de Lagrange,
TPZGeoElBC, GMRES com precondicionador, condensacao estatica, solucao
analitica, TPZSimpleTimer, TPZElementGroup, vizinhanca por TPZCompElSide,
Pardiso condicional no CMake), reescrita no jeito de um aluno; metade em
portugues. Nenhum trecho foi copiado dos projetos.

Conjunto de MEDIDA: escrito antes de ver qualquer resposta; nao ajustar
nada do assistente mirando estas perguntas. Checks poucos e conservadores,
conferidos no fonte do NeoPZ (base_de_dados/neopz); a nota que vale e a da
rubrica.

Uso:  uv run evals/eval_integracoes.py --conjunto uso_real --executar
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from checks_eval import (  # noqa: E402
    _codigo_nao_tem, _compilou, _prosa_tem, _sem_avisos_semanticos, _tem,
)

CASOS_USO_REAL = [
    {
        # Material/TPZNullMaterial.h, Material/TPZNullMaterialCS.h,
        # Material/TPZLagrangeMultiplierCS.h
        "nome": "u_material_nulo_interface",
        "biblioteca": "multifisica",
        "tipo": "teoria", "receita": None, "programa": False,
        "pergunta": ("preciso de uns elementos de interface na malha multifisica so pra "
                     "segurar o multiplicador de lagrange entre o fluxo e a pressao, eles "
                     "nao contribuem com nada sozinhos. que material eu coloco neles?"),
        "checks": {
            "material":          _prosa_tem(r"TPZNullMaterial|TPZLagrangeMultiplierCS"),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    {
        # Mesh/pzgeoelbc.h: TPZGeoElBC(const TPZGeoElSide &elside, int matid)
        "nome": "u_geoelbc_lados",
        "biblioteca": "malha",
        "tipo": "codigo", "receita": None, "programa": False,
        "pergunta": ("I already have a 2D TPZGeoMesh. How do I add 1D elements with material "
                     "id 5 on every element side that lies on x = 0, so I can put a boundary "
                     "condition there? Show the loop."),
        "checks": {
            "geoelbc":           _tem(r"\bTPZGeoElBC\b"),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    {
        # Analysis/TPZAnalysis.h: namespace Precond { enum Type { Jacobi, BlockJacobi, ...} },
        # BuildPreconditioner(Precond::Type, bool); Solvers/pzstepsolver.h: SetGMRES
        "nome": "u_gmres_precond_antigo",
        "biblioteca": "solver",
        "tipo": "codigo", "receita": None, "programa": False,
        "pergunta": ("achei num codigo antigo do lab isso aqui:\n"
                     "TPZMatrixSolver<STATE> *precond = an.BuildPreconditioner(TPZAnalysis::EBlockJacobi, true);\n"
                     "mas nao compila mais. como faco GMRES com precondicionador block jacobi "
                     "no neopz atual?"),
        "checks": {
            "gmres":             _tem(r"SetGMRES\s*\("),
            "enum_novo":         _tem(r"Precond::BlockJacobi"),
            "sem_enum_antigo":   _codigo_nao_tem(r"TPZAnalysis::EBlockJacobi"),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    {
        # Mesh/TPZCompMeshTools.h: CondenseElements / CreatedCondensedElements;
        # Mesh/pzcondensedcompel.h
        "nome": "u_condensacao_mista",
        "biblioteca": "multifisica",
        "tipo": "codigo", "receita": None, "programa": False,
        "pergunta": ("Write a snippet that statically condenses the internal equations of my "
                     "mixed Darcy TPZMultiphysicsCompMesh before I assemble, so the global "
                     "system only has the flux-boundary and average-pressure equations."),
        "checks": {
            "condensa":          _tem(r"CondenseElements|CreatedCondensedElements|TPZCondensedCompEl"),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    {
        # Pre/TPZAnalyticSolution.h: TLaplaceExample1, enum EExactSol {..., ESinSin, ...},
        # ExactSolution(); Material/TPZMatError.h: SetExactSol
        "nome": "u_solucao_analitica_laplace",
        "biblioteca": "convergencia",
        "tipo": "codigo", "receita": None, "programa": True,
        "pergunta": ("quero usar o TLaplaceExample1 do neopz com a solucao sin sin pra testar "
                     "meu poisson 2d. faz um programa completo que resolve com p=1 em malhas "
                     "4x4, 8x8 e 16x16 e imprime o erro L2 de cada uma"),
        "checks": {
            "exemplo":           _tem(r"\bTLaplaceExample1\b"),
            "regras_semanticas": _sem_avisos_semanticos,
            "compilou":          _compilou,
        },
    },
    {
        # Util/TPZSimpleTimer.h: TPZSimpleTimer(const std::string&), ReturnTimeDouble()
        "nome": "u_timer",
        "biblioteca": "utilitarios",
        "tipo": "teoria", "receita": None, "programa": False,
        "pergunta": "Is there a NeoPZ class to time how long Assemble and Solve take?",
        "checks": {
            "timer":             _prosa_tem(r"\bTPZSimpleTimer\b"),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    {
        # Mesh/pzelementgroup.h: class TPZElementGroup : public TPZCompEl
        "nome": "u_element_group",
        "biblioteca": "multifisica",
        "tipo": "teoria", "receita": None, "programa": False,
        "pergunta": "pra que serve o TPZElementGroup? vi em todo projeto de misto do lab",
        "checks": {
            "classe":            _prosa_tem(r"\bTPZElementGroup\b"),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    {
        # Mesh/pzcompel.h: TPZCompElSide; Mesh/pzgeoelside.h: TPZGeoElSide
        "nome": "u_vizinhos_compelside",
        "biblioteca": "malha",
        "tipo": "codigo", "receita": None, "programa": False,
        "pergunta": ("como eu percorro os elementos computacionais vizinhos de cada lado de um "
                     "elemento? quero achar, pra cada aresta, quem ta do outro lado"),
        "checks": {
            "vizinhanca":        _tem(r"TPZCompElSide|TPZGeoElSide"),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    {
        # cmake/NeoPZConfig.cmake.in: PZ_USING_MKL; cmake/EnableMKL.cmake
        "nome": "u_cmake_mkl_condicional",
        "biblioteca": "cmake",
        "tipo": "codigo", "receita": None, "programa": False,
        "pergunta": ("My project does find_package(NeoPZ REQUIRED). I want my code to use the "
                     "Pardiso solver only when NeoPZ was built with MKL and fall back otherwise. "
                     "How do I check that in the C++ code?"),
        "checks": {
            "macro":             _tem(r"PZ_USING_MKL"),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    {
        # Post/TPZVTKGenerator.h; Material/DarcyFlow/TPZMixedDarcyFlow.h;
        # Pre/TPZHDivApproxCreator.h
        "nome": "u_darcy_misto_vtk",
        "biblioteca": "multifisica",
        "tipo": "codigo", "receita": None, "programa": True,
        "pergunta": ("Write a complete program for mixed Darcy flow on [0,1]^2 with a 4x4 quad "
                     "mesh, pressure 1 on the left side and 0 on the right, no-flow on top and "
                     "bottom, using TPZMixedDarcyFlow and TPZHDivApproxCreator, solve it and "
                     "write the flux and the pressure to a VTK file."),
        "checks": {
            "material":          _tem(r"\bTPZMixedDarcyFlow\b"),
            "vtk":               _tem(r"TPZVTKGenerator|DefineGraphMesh"),
            "regras_semanticas": _sem_avisos_semanticos,
            "compilou":          _compilou,
        },
    },
]
