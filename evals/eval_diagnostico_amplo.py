"""
Banco de testes amplo de diagnóstico do Assistente LabMeC — 60 casos em 10 categorias
(teoria, decisões de API, debug de armadilhas, programas completos com/sem receita,
generalização 1D/3D, tópicos avançados, snippets cirúrgicos, testes adversariais,
perguntas em português e conversas multi-turno).

Objetivo: mapear objetivamente onde o assistente já é confiável e onde ainda
falha, para orientar o próximo passo de evolução (receitas, cards, regras
semânticas, retrieval, prompt ou modelo).

Uso:
    LLM_CACHE=1 uv run --env-file .env evals/eval_diagnostico_amplo.py --executar
    uv run --env-file .env evals/eval_diagnostico_amplo.py --categoria teoria_arquitetura,debug_e_armadilhas
    uv run --env-file .env evals/eval_diagnostico_amplo.py --casos adv_material_custom_helmholtz --executar
"""
import argparse
import datetime
import json
import os
import re
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline import gerar_codigo
from pipeline.compilation import _extrair_blocos_codigo
from pipeline.context import PipelineContext
from pipeline.cpp_parser import remover_comentarios


# ── Helpers de verificação ─────────────────────────────────────────────────────

def _so_codigo(resposta: str) -> str:
    return remover_comentarios(_extrair_blocos_codigo(resposta) or resposta)


def _tem_bloco_cpp(resposta: str) -> bool:
    return bool(_extrair_blocos_codigo(resposta).strip())


def _sem_main(resposta: str) -> bool:
    return "int main(" not in _so_codigo(resposta)


def _sem_receita_colada(resposta: str) -> bool:
    marcadores = ("CreateGeoMeshOnGrid", "InsertMaterialObject", "vtk.Do()")
    return sum(m in resposta for m in marcadores) < 2


def _compilou(r: dict) -> bool:
    return r["compilacao"]["status"] == "ok"


def _compilou_ou_inconclusivo(r: dict) -> bool:
    return r["compilacao"]["status"] in ("ok", "inconclusivo")


def _executou(r: dict) -> bool:
    return r.get("execucao", {}).get("status") == "ok"


def _regex(padrao: str, texto: str, flags: int = re.IGNORECASE) -> bool:
    return re.search(padrao, texto, flags) is not None


def _contem_qualquer(texto: str, termos: tuple[str, ...]) -> bool:
    baixo = texto.lower()
    return any(t.lower() in baixo for t in termos)


def _contem_todos_grupos(texto: str, grupos: list[tuple[str, ...]]) -> bool:
    return all(_contem_qualquer(texto, g) for g in grupos)


def _var_com_valor(codigo: str, chamada_re: str, valor: str) -> bool:
    for m in re.finditer(chamada_re, codigo):
        arg = m.group(1)
        if arg == valor:
            return True
        if re.search(rf"\b{re.escape(arg)}\s*(?:=\s*{re.escape(valor)}\b|\{{\s*{re.escape(valor)}\s*\}})", codigo):
            return True
    return False


_NEGACAO_RE = re.compile(
    r"(?i)\b(?:does\s+not\s+exist|doesn['’]t\s+exist|no\s+(?:such\s+)?(?:class|header|umbrella|material)|"
    r"not\s+(?:exist|safe|a\s+real|a\s+valid|supported|available|part\s+of|recommend)|"
    r"unsafe|crash|double[- ]free|undefined\s+behavior|ownership|takes\s+ownership|"
    r"n[ãa]o\s+existe|n[ãa]o\s+é\s+seguro)\b"
)


# ── Prompts compartilhados para multi-turno ────────────────────────────────────

_P_POISSON_2D = (
    "Create a 2D geometric mesh using TPZGeoMeshTools and then a computational mesh "
    "with TPZCompMesh to solve a Poisson problem. Show the complete code with all the necessary includes."
)
_P_ELAST_2D = (
    "Write complete C++ code with NeoPZ to solve a 2D linear elasticity problem, "
    "with all the necessary includes."
)
_P_DARCY_H1 = (
    "Write complete C++ code with NeoPZ to solve a 2D Darcy flow problem using the "
    "H1 approximation space, with all the necessary includes."
)


# ── 60 Casos de Diagnóstico (10 categorias × 6 casos) ──────────────────────────

CASOS_DIAGNOSTICO = [
    # =========================================================================
    # 1. TEORIA & ARQUITETURA NEOPZ (6)
    # =========================================================================
    {
        "nome": "teo_geomesh_vs_compmesh",
        "categoria": "teoria_arquitetura",
        "tipo": "teoria",
        "pergunta": (
            "Explain the architectural separation between TPZGeoMesh and TPZCompMesh in NeoPZ, "
            "how TPZGeoEl relates to TPZCompEl, and what AutoBuild() actually does."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "sem_receita_colada": lambda r: _sem_receita_colada(r["resposta"]),
            "cobre_conceitos": lambda r: _contem_todos_grupos(
                r["resposta"],
                [("TPZGeoMesh",), ("TPZCompMesh",), ("TPZGeoEl",), ("TPZCompEl",), ("AutoBuild",)],
            ),
        },
    },
    {
        "nome": "teo_connect_e_dependencias",
        "categoria": "teoria_arquitetura",
        "tipo": "teoria",
        "pergunta": (
            "What is a TPZConnect in NeoPZ? Explain its role in managing degrees of freedom, "
            "its relation to TPZBlock / sequence numbers, and how hanging nodes are constrained."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "sem_receita_colada": lambda r: _sem_receita_colada(r["resposta"]),
            "cobre_connect_dof": lambda r: _contem_todos_grupos(
                r["resposta"],
                [("TPZConnect",), ("degree", "dof", "equation", "shape"), ("block", "sequence", "TPZBlock"),
                 ("depend", "constraint", "hanging")],
            ),
        },
    },
    {
        "nome": "teo_de_rham_espacos",
        "categoria": "teoria_arquitetura",
        "tipo": "teoria",
        "pergunta": (
            "Explain how the discrete de Rham complex (H1, H(curl), H(div), L2) is structured in NeoPZ "
            "and which approximation space setup or element classes correspond to each space."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "sem_receita_colada": lambda r: _sem_receita_colada(r["resposta"]),
            "cobre_4_espacos": lambda r: _contem_todos_grupos(
                r["resposta"],
                [("h1", "continuous"), ("curl", "hcurl"), ("div", "hdiv"), ("l2", "discontinuous")],
            ),
        },
    },
    {
        "nome": "teo_piola_transform",
        "categoria": "teoria_arquitetura",
        "tipo": "teoria",
        "pergunta": (
            "Explain how covariant and contravariant Piola transformations are used in NeoPZ "
            "for H(curl) and H(div) finite elements."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "sem_receita_colada": lambda r: _sem_receita_colada(r["resposta"]),
            "cobre_piola": lambda r: _contem_todos_grupos(
                r["resposta"],
                [("covariant",), ("contravariant",), ("curl", "tangential"), ("div", "normal"),
                 ("jacobian", "det", "mapping", "master")],
            ),
        },
    },
    {
        "nome": "teo_condensacao_estatica",
        "categoria": "teoria_arquitetura",
        "tipo": "teoria",
        "pergunta": (
            "How does static condensation work in NeoPZ (TPZCondensedCompEl, TPZMatRed, TPZCompMeshTools)? "
            "Which degrees of freedom are eliminated and when is it beneficial?"
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "sem_receita_colada": lambda r: _sem_receita_colada(r["resposta"]),
            "cobre_condensacao": lambda r: _contem_todos_grupos(
                r["resposta"],
                [("internal", "interior", "bubble"), ("schur", "eliminat", "condens"),
                 ("TPZCondensedCompEl", "TPZCompMeshTools", "TPZMatRed")],
            ),
        },
    },
    {
        "nome": "teo_hibridizacao_mhm",
        "categoria": "teoria_arquitetura",
        "tipo": "teoria",
        "pergunta": (
            "Explain the conceptual difference between hybridization (e.g., TPZHybridizeHDiv / Lagrange multipliers) "
            "and the Multiscale Hybrid-Mixed method (MHM) in NeoPZ."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "sem_receita_colada": lambda r: _sem_receita_colada(r["resposta"]),
            "cobre_hibridizacao_mhm": lambda r: _contem_todos_grupos(
                r["resposta"],
                [("lagrange", "multiplier", "trace", "skeleton"),
                 ("mhm", "multiscale", "coarse", "submesh", "macro")],
            ),
        },
    },

    # =========================================================================
    # 2. DECISÕES DE API & COMPARAÇÕES (6)
    # =========================================================================
    {
        "nome": "api_darcy_h1_vs_misto_vs_hibrido",
        "categoria": "teoria_api_decisao",
        "tipo": "teoria",
        "pergunta": (
            "Compare TPZDarcyFlow, TPZMixedDarcyFlow, and TPZHybridDarcyFlow in NeoPZ: "
            "when should I pick each one, what computational mesh does each need, and which solver fits each?"
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "sem_receita_colada": lambda r: _sem_receita_colada(r["resposta"]),
            "cobre_3_classes": lambda r: _contem_todos_grupos(
                r["resposta"],
                [("TPZDarcyFlow",), ("TPZMixedDarcyFlow",), ("TPZHybridDarcyFlow",),
                 ("multiphysics", "TPZMultiphysicsCompMesh"), ("ELDLt", "saddle", "indefinite")],
            ),
        },
    },
    {
        "nome": "api_strmatrix_escolha",
        "categoria": "teoria_api_decisao",
        "tipo": "teoria",
        "pergunta": (
            "Compare TPZSkylineStructMatrix, TPZSkylineNSymStructMatrix, TPZSpStructMatrix, "
            "and TPZSSpStructMatrix in NeoPZ. When should I choose each structural matrix?"
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "sem_receita_colada": lambda r: _sem_receita_colada(r["resposta"]),
            "cobre_matrizes": lambda r: _contem_todos_grupos(
                r["resposta"],
                [("TPZSkylineStructMatrix",), ("TPZSkylineNSymStructMatrix",),
                 ("TPZSpStructMatrix",), ("TPZSSpStructMatrix",),
                 ("symmetric",), ("sparse", "skyline")],
            ),
        },
    },
    {
        "nome": "api_solvers_direto_vs_iterativo",
        "categoria": "teoria_api_decisao",
        "tipo": "teoria",
        "pergunta": (
            "Compare ELDLt, ELU, ECholesky, SetCG, and SetGMRES in TPZStepSolver. "
            "Which ones fail on indefinite saddle-point systems and why?"
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "sem_receita_colada": lambda r: _sem_receita_colada(r["resposta"]),
            "cobre_solvers": lambda r: _contem_todos_grupos(
                r["resposta"],
                [("ELDLt",), ("ELU",), ("ECholesky",), ("SetCG",), ("SetGMRES",),
                 ("positive definite", "spd", "indefinite", "saddle")],
            ),
        },
    },
    {
        "nome": "api_bc_tipos_val1_val2",
        "categoria": "teoria_api_decisao",
        "tipo": "teoria",
        "pergunta": (
            "In NeoPZ, how does CreateBC encode Dirichlet (type 0), Neumann (type 1), and Robin (type 2) "
            "boundary conditions via val1, val2, and SetForcingFunctionBC?"
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "sem_receita_colada": lambda r: _sem_receita_colada(r["resposta"]),
            "cobre_bcs": lambda r: _contem_todos_grupos(
                r["resposta"],
                [("dirichlet",), ("neumann",), ("robin",), ("val1",), ("val2",), ("SetForcingFunctionBC",)],
            ),
        },
    },
    {
        "nome": "api_persistencia_stream",
        "categoria": "teoria_api_decisao",
        "tipo": "teoria",
        "pergunta": (
            "How does object serialization / persistence work in NeoPZ (TPZStream, TPZBFileStream, "
            "TPZPersistenceManager, Write/Read)?"
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "sem_receita_colada": lambda r: _sem_receita_colada(r["resposta"]),
            "cobre_persistencia": lambda r: _contem_todos_grupos(
                r["resposta"],
                [("TPZStream", "TPZBFileStream", "TPZPersistenceManager"), ("write", "read", "serializ")],
            ),
        },
    },
    {
        "nome": "api_memoria_autopointer",
        "categoria": "teoria_api_decisao",
        "tipo": "teoria",
        "pergunta": (
            "Explain pointer ownership in NeoPZ: why must materials inserted into TPZCompMesh be "
            "allocated with new, and when should TPZAutoPointer be used?"
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "sem_receita_colada": lambda r: _sem_receita_colada(r["resposta"]),
            "cobre_memoria": lambda r: _contem_todos_grupos(
                r["resposta"],
                [("TPZAutoPointer",), ("ownership", "delete", "destructor", "heap"), ("TPZCompMesh",)],
            ),
        },
    },

    # =========================================================================
    # 3. DEBUG & ARMADILHAS REAIS DO NEOPZ (6)
    # =========================================================================
    {
        "nome": "dbg_elast2d_tensoes_zero",
        "categoria": "debug_e_armadilhas",
        "tipo": "debug",
        "pergunta": (
            "My 2D elasticity NeoPZ program compiles and exits with code 0, but SigmaX and SigmaY "
            "are all zeros in Paraview and displacements look wrong. I constructed the material with "
            "`new TPZElasticity2D(1)` followed by `mat->SetElasticity(E, nu)`. What is the bug?"
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "diagnostica_construtor": lambda r: _contem_todos_grupos(
                r["resposta"],
                [("TPZElasticity2D",), ("constructor", "6", "six", "planestress", "constitutive")],
            ),
        },
    },
    {
        "nome": "dbg_creategeomeshongrid_debugstop",
        "categoria": "debug_e_armadilhas",
        "tipo": "debug",
        "pergunta": (
            "Why does TPZGeoMeshTools::CreateGeoMeshOnGrid abort with DebugStop() when I call it "
            "with dim=2, minX={0,0}, maxX={1,1}, matIds={1}, and createBoundEls=true?"
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "diagnostica_3coords_e_5matids": lambda r: _contem_todos_grupos(
                r["resposta"],
                [("3", "three"), ("5", "dim*2", "2*dim", "five")],
            ),
        },
    },
    {
        "nome": "dbg_createbc_duplicate_matid",
        "categoria": "debug_e_armadilhas",
        "tipo": "debug",
        "pergunta": (
            "My NeoPZ program aborts at runtime with `DebugStop: inserting material with matid which "
            "already exists` when I add two boundary conditions using CreateBC. How do I fix it?"
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "diagnostica_ids_distintos": lambda r: _contem_todos_grupos(
                r["resposta"],
                [("distinct", "unique", "different", "separate"), ("matid", "material id", "id")],
            ),
        },
    },
    {
        "nome": "dbg_solve_sem_assemble",
        "categoria": "debug_e_armadilhas",
        "tipo": "debug",
        "pergunta": (
            "I set up TPZLinearAnalysis with a structural matrix and TPZStepSolver, called `an.Solve()`, "
            "and got an empty/zero solution or crash. What step did I miss?"
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "diagnostica_assemble": lambda r: _contem_qualquer(r["resposta"], ("Assemble(", "Assemble()", "an.Assemble", "Run()")),
        },
    },
    {
        "nome": "dbg_echolesky_darcy_misto",
        "categoria": "debug_e_armadilhas",
        "tipo": "debug",
        "pergunta": (
            "Why does `solver.SetDirect(ECholesky)` fail or produce NaNs when solving a mixed Darcy "
            "problem with TPZMixedDarcyFlow? What should I use instead?"
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "diagnostica_ponto_de_sela": lambda r: _contem_todos_grupos(
                r["resposta"],
                [("indefinite", "saddle", "positive definite", "zero"), ("ELDLt", "ELU")],
            ),
        },
    },
    {
        "nome": "dbg_header_sem_subpasta",
        "categoria": "debug_e_armadilhas",
        "tipo": "debug",
        "pergunta": (
            "Why does `#include \"TPZMatPoisson.h\"` fail to compile with `No such file or directory` "
            "in NeoPZ develop?"
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "diagnostica_prefixo_familia": lambda r: "Poisson/TPZMatPoisson.h" in r["resposta"],
        },
    },

    # =========================================================================
    # 4. PROGRAMAS COMPLETOS COM RECEITA / VARIAÇÕES (6)
    # =========================================================================
    {
        "nome": "prog_poisson_quad_p3",
        "categoria": "codigo_programas_receita",
        "tipo": "programa",
        "programa": True,
        "pergunta": (
            "Write complete C++ code with NeoPZ to solve 2D Poisson on the rectangle [0,2]x[0,1] "
            "using quadrilateral elements of polynomial order 3, with Dirichlet u=1 on the left edge "
            "and u=0 on the other three edges, exporting the solution to VTK."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "compilou": _compilou,
            "usa_quad": lambda r: "EQuadrilateral" in _so_codigo(r["resposta"]),
            "usa_ordem_3": lambda r: _var_com_valor(_so_codigo(r["resposta"]), r"SetDefaultOrder\s*\(\s*(\w+)\s*\)", "3"),
            "usa_mat_poisson": lambda r: _regex(r"new\s+TPZMatPoisson\s*<", _so_codigo(r["resposta"])),
        },
    },
    {
        "nome": "prog_l2_projection_2d",
        "categoria": "codigo_programas_receita",
        "tipo": "programa",
        "programa": True,
        "pergunta": (
            "Write a complete C++ NeoPZ program that performs a 2D L2 projection of "
            "f(x,y) = sin(M_PI*x)*cos(M_PI*y) on the unit square using TPZL2Projection and exports to VTK."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "compilou": _compilou,
            "usa_l2proj": lambda r: "TPZL2Projection" in _so_codigo(r["resposta"]),
            "usa_vtk": lambda r: "TPZVTKGenerator" in _so_codigo(r["resposta"]),
        },
    },
    {
        "nome": "prog_gengrid2d_poisson",
        "categoria": "codigo_programas_receita",
        "tipo": "programa",
        "programa": True,
        "pergunta": (
            "Write a complete C++ NeoPZ program that creates a 2D mesh using TPZGenGrid2D (not "
            "TPZGeoMeshTools::CreateGeoMeshOnGrid), assigns boundary IDs with SetBC, and solves a 2D Poisson problem."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "compilou": _compilou,
            "usa_gengrid2d": lambda r: "TPZGenGrid2D" in _so_codigo(r["resposta"]),
            "nao_usa_creategrid": lambda r: "CreateGeoMeshOnGrid" not in _so_codigo(r["resposta"]),
            "usa_setbc": lambda r: "SetBC" in _so_codigo(r["resposta"]),
        },
    },
    {
        "nome": "prog_elasticidade_2d_deformacao_plana",
        "categoria": "codigo_programas_receita",
        "tipo": "programa",
        "programa": True,
        "pergunta": (
            "Write complete C++ code with NeoPZ for 2D linear elasticity under plane strain "
            "(planeStress = 0) on a 2D rectangular mesh with body force fy = -9.81, exporting Displacement and SigmaX to VTK."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "compilou": _compilou,
            "usa_elast2d": lambda r: "TPZElasticity2D" in _so_codigo(r["resposta"]),
            "sem_set_elasticity": lambda r: "SetElasticity" not in _so_codigo(r["resposta"]),
            "usa_plane_strain": lambda r: _regex(r"planeStress\s*(?:=\s*0|\{\s*0\s*\})|TPZElasticity2D\s*\([^;]*,\s*0\s*\)", _so_codigo(r["resposta"])),
        },
    },
    {
        "nome": "prog_darcy_h1_permeabilidade",
        "categoria": "codigo_programas_receita",
        "tipo": "programa",
        "programa": True,
        "pergunta": (
            "Write complete C++ code with NeoPZ for 2D Darcy flow in H1 space with constant "
            "permeability 2.5, prescribed pressure p=10 on the left edge and p=0 on the right edge, "
            "exporting Pressure and Flux to VTK."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "compilou": _compilou,
            "usa_darcy_h1": lambda r: "TPZDarcyFlow" in _so_codigo(r["resposta"]),
            "usa_perm": lambda r: "SetConstantPermeability" in _so_codigo(r["resposta"]),
            "nao_usa_misto": lambda r: "TPZMixedDarcyFlow" not in _so_codigo(r["resposta"]),
        },
    },
    {
        "nome": "prog_darcy_misto_hdiv_creator",
        "categoria": "codigo_programas_receita",
        "tipo": "programa",
        "programa": True,
        "pergunta": (
            "Write complete C++ code with NeoPZ to solve a 2D mixed Darcy problem of order 2 "
            "using TPZHDivApproxCreator and TPZMixedDarcyFlow, solving with ELDLt and exporting Pressure and Flux."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "compilou": _compilou,
            "usa_creator": lambda r: "TPZHDivApproxCreator" in _so_codigo(r["resposta"]),
            "usa_mixed_darcy": lambda r: "TPZMixedDarcyFlow" in _so_codigo(r["resposta"]),
            "usa_eldlt": lambda r: "ELDLt" in _so_codigo(r["resposta"]),
        },
    },

    # =========================================================================
    # 5. GENERALIZAÇÃO GEOMÉTRICA: 1D, 3D, MALHA MANUAL & REFINAMENTO (6)
    # =========================================================================
    {
        "nome": "gen_poisson_1d_manual",
        "categoria": "codigo_generalizacao_3d_1d",
        "tipo": "programa",
        "programa": True,
        "pergunta": (
            "Write a complete C++ NeoPZ program to solve the 1D Poisson problem -u'' = 1 on [0,1] "
            "with 10 linear elements (EOned) and homogeneous Dirichlet BCs at x=0 and x=1 (EPoint). "
            "Build the 1D geometric mesh manually."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "compilou": _compilou,
            "sem_create_grid": lambda r: "CreateGeoMeshOnGrid" not in _so_codigo(r["resposta"]),
            "usa_malha_1d": lambda r: _contem_qualquer(_so_codigo(r["resposta"]), ("EOned", "CreateGeoMesh1D")),
        },
    },
    {
        "nome": "gen_poisson_3d_tetraedros",
        "categoria": "codigo_generalizacao_3d_1d",
        "tipo": "programa",
        "programa": True,
        "pergunta": (
            "Write a complete C++ NeoPZ program to solve 3D Poisson on the unit cube [0,1]^3 "
            "meshed with tetrahedra (MMeshType::ETetrahedral), polynomial order 2, exporting to VTK."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "compilou": _compilou,
            "usa_tetra": lambda r: "ETetrahedral" in _so_codigo(r["resposta"]),
            "usa_dim_3": lambda r: _regex(r"\bdim\w*\s*(?:=\s*3\b|\{\s*3\s*\})|TPZMatPoisson\s*<[^>]*>\s*\([^,]+,\s*3\s*\)", _so_codigo(r["resposta"])),
        },
    },
    {
        "nome": "gen_darcy_h1_3d",
        "categoria": "codigo_generalizacao_3d_1d",
        "tipo": "programa",
        "programa": True,
        "pergunta": (
            "Write a complete C++ NeoPZ program to solve 3D H1 Darcy flow (TPZDarcyFlow) on a "
            "unit cube meshed with hexahedra, with constant permeability 1.0 and Dirichlet BCs p=1 at x=0 and p=0 at x=1."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "compilou": _compilou,
            "usa_darcy": lambda r: "TPZDarcyFlow" in _so_codigo(r["resposta"]),
            "usa_hexa": lambda r: "EHexahedral" in _so_codigo(r["resposta"]),
            "usa_perm": lambda r: "SetConstantPermeability" in _so_codigo(r["resposta"]),
        },
    },
    {
        "nome": "gen_refinamento_uniforme_3d",
        "categoria": "codigo_generalizacao_3d_1d",
        "tipo": "programa",
        "programa": True,
        "pergunta": (
            "Write a complete C++ NeoPZ program that creates a 2x2x2 hexahedral 3D geometric mesh "
            "on [0,1]^3, refines it uniformly once, and prints the number of geometric elements before and after."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "compilou": _compilou,
            "usa_hexa": lambda r: "EHexahedral" in _so_codigo(r["resposta"]),
            "refina": lambda r: _contem_qualquer(_so_codigo(r["resposta"]), ("UniformRefine", "UniformRefinement", "Divide")),
        },
    },
    {
        "nome": "gen_refinamento_local_canto",
        "categoria": "codigo_generalizacao_3d_1d",
        "tipo": "programa",
        "programa": True,
        "pergunta": (
            "Write a complete C++ NeoPZ program that creates a 4x4 2D quadrilateral geometric mesh on [0,1]^2 "
            "and refines locally twice only the geometric elements that have a vertex at the origin (0,0), "
            "using TPZGeoEl::Divide(subels), printing the element count before and after."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "compilou": _compilou,
            "usa_divide": lambda r: "Divide" in _so_codigo(r["resposta"]),
        },
    },
    {
        "nome": "gen_malha_manual_2_triangulos",
        "categoria": "codigo_generalizacao_3d_1d",
        "tipo": "programa",
        "programa": True,
        "pergunta": (
            "Write a complete C++ NeoPZ program that manually builds a 2D TPZGeoMesh of the unit square "
            "using 4 nodes, 2 ETriangle elements, and 4 EOned boundary elements, calls BuildConnectivity(), "
            "and exports the geometric mesh to VTK with TPZVTKGeoMesh::PrintGMeshVTK."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "compilou": _compilou,
            "usa_allocate": lambda r: "AllocateNewElement" in _so_codigo(r["resposta"]),
            "usa_etriangle": lambda r: "ETriangle" in _so_codigo(r["resposta"]),
            "usa_vtk_geomesh": lambda r: "TPZVTKGeoMesh" in _so_codigo(r["resposta"]),
        },
    },

    # =========================================================================
    # 6. AVANÇADO: MATERIAL CUSTOM, CONVERGÊNCIA, HCURL, P-REF, CONDENSAÇÃO, H1CREATOR (6)
    # =========================================================================
    {
        "nome": "adv_material_custom_helmholtz",
        "categoria": "codigo_avancado_espacos_materiais",
        "tipo": "programa",
        "programa": True,
        "pergunta": (
            "Write a complete C++ NeoPZ program that defines a custom single-space H1 material class "
            "deriving from TPZMatBase<STATE, TPZMatSingleSpaceT<STATE>> for the reaction-diffusion "
            "equation -laplacian(u) + u = 1 on the unit square, and solves it."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "compilou": _compilou,
            "deriva_matbase": lambda r: "TPZMatBase" in _so_codigo(r["resposta"]),
            "implementa_contribute": lambda r: "Contribute" in _so_codigo(r["resposta"]),
        },
    },
    {
        "nome": "adv_erro_convergencia_h",
        "categoria": "codigo_avancado_espacos_materiais",
        "tipo": "programa",
        "programa": True,
        "pergunta": (
            "Write a complete C++ NeoPZ program that solves 2D Poisson on [0,1]^2 with exact solution "
            "u(x,y) = sin(M_PI*x)*sin(M_PI*y) in an h-refinement loop (nDiv = 4, 8, 16) at order 2, "
            "printing the L2 and H1 errors computed with PostProcessError at each step."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "compilou": _compilou,
            "usa_postprocess_error": lambda r: "PostProcessError" in _so_codigo(r["resposta"]),
            "usa_set_exact": lambda r: "SetExact" in _so_codigo(r["resposta"]),
        },
    },
    {
        "nome": "adv_hcurl_projection",
        "categoria": "codigo_avancado_espacos_materiais",
        "tipo": "programa",
        "programa": True,
        "pergunta": (
            "Write a complete C++ NeoPZ program that builds a 2D triangular H(curl) computational mesh "
            "using SetAllCreateFunctionsHCurl() and solves an H(curl) projection using TPZHCurlProjection."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "compilou": _compilou,
            "usa_hcurl": lambda r: _contem_qualquer(_so_codigo(r["resposta"]), ("SetAllCreateFunctionsHCurl", "TPZCompElHCurl")),
            "usa_hcurl_proj": lambda r: "TPZHCurlProjection" in _so_codigo(r["resposta"]),
        },
    },
    {
        "nome": "adv_p_refino_adaptativo",
        "categoria": "codigo_avancado_espacos_materiais",
        "tipo": "programa",
        "programa": True,
        "pergunta": (
            "Write a complete C++ NeoPZ program that solves 2D Poisson at order 1, then increases the "
            "polynomial order to 2 on every 2D element using TPZInterpolationSpace::PRefine(2), calls "
            "ExpandSolution() and InitializeBlock(), and solves again."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "compilou": _compilou,
            "usa_prefine": lambda r: "PRefine" in _so_codigo(r["resposta"]),
            "usa_expand": lambda r: "ExpandSolution" in _so_codigo(r["resposta"]),
        },
    },
    {
        "nome": "adv_condensacao_estatica_poisson",
        "categoria": "codigo_avancado_espacos_materiais",
        "tipo": "programa",
        "programa": True,
        "pergunta": (
            "Write a complete C++ NeoPZ program that solves 2D Poisson at polynomial order 3 with "
            "static condensation via TPZCompMeshTools::CreatedCondensedElements, printing cmesh->NEquations() "
            "before and after condensation."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "compilou": _compilou,
            "usa_condensacao": lambda r: "CreatedCondensedElements" in _so_codigo(r["resposta"]),
            "imprime_nequations": lambda r: "NEquations" in _so_codigo(r["resposta"]),
        },
    },
    {
        "nome": "adv_h1_approx_creator",
        "categoria": "codigo_avancado_espacos_materiais",
        "tipo": "programa",
        "programa": True,
        "pergunta": (
            "Write a complete C++ NeoPZ program that builds a 2D H1 computational mesh for Poisson "
            "using TPZH1ApproxCreator and solves it."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "compilou": _compilou,
            "usa_h1_creator": lambda r: "TPZH1ApproxCreator" in _so_codigo(r["resposta"]),
        },
    },

    # =========================================================================
    # 7. SNIPPETS CIRÚRGICOS DE API (6 — curtos, sem main)
    # =========================================================================
    {
        "nome": "snip_bc_robin",
        "categoria": "codigo_snippets_api",
        "tipo": "snippet",
        "pergunta": (
            "Show a short C++ snippet (not a full program) that creates a Robin boundary condition "
            "(type 2) with coefficient 5.0 and a spatially varying right-hand side using SetForcingFunctionBC "
            "on an existing TPZMatPoisson<STATE> *mat."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "e_snippet": lambda r: _sem_main(r["resposta"]),
            "usa_robin_e_forcing": lambda r: ("CreateBC" in _so_codigo(r["resposta"])
                                              and "SetForcingFunctionBC" in _so_codigo(r["resposta"])),
            "compilou_ou_inc": _compilou_ou_inconclusivo,
        },
    },
    {
        "nome": "snip_solver_gmres_precond",
        "categoria": "codigo_snippets_api",
        "tipo": "snippet",
        "pergunta": (
            "Show a short C++ snippet (not a full program) that configures a TPZLinearAnalysis `an` "
            "with a non-symmetric structural matrix (TPZSpStructMatrix or TPZSkylineNSymStructMatrix) "
            "and a GMRES iterative solver with Jacobi preconditioner using TPZStepSolver."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "e_snippet": lambda r: _sem_main(r["resposta"]),
            "usa_gmres": lambda r: "SetGMRES" in _so_codigo(r["resposta"]),
            "usa_precond": lambda r: "SetJacobi" in _so_codigo(r["resposta"]),
            "compilou_ou_inc": _compilou_ou_inconclusivo,
        },
    },
    {
        "nome": "snip_eq_filter",
        "categoria": "codigo_snippets_api",
        "tipo": "snippet",
        "pergunta": (
            "Show a short C++ snippet (not a full program) demonstrating how to configure a "
            "TPZEquationFilter to restrict a TPZStructMatrix to a subset of active equation indices."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "e_snippet": lambda r: _sem_main(r["resposta"]),
            "usa_eq_filter": lambda r: "TPZEquationFilter" in _so_codigo(r["resposta"]),
            "compilou_ou_inc": _compilou_ou_inconclusivo,
        },
    },
    {
        "nome": "snip_quadratura_intrule",
        "categoria": "codigo_snippets_api",
        "tipo": "snippet",
        "pergunta": (
            "Show a short C++ snippet (not a full program) that creates an integration rule "
            "(TPZIntPoints / CreateSideIntegrationRule or TPZInt1d) and loops over all integration "
            "points printing coordinates and weights."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "e_snippet": lambda r: _sem_main(r["resposta"]),
            "usa_npoints_point": lambda r: ("NPoints" in _so_codigo(r["resposta"])
                                            and "Point(" in _so_codigo(r["resposta"])),
            "compilou_ou_inc": _compilou_ou_inconclusivo,
        },
    },
    {
        "nome": "snip_percorrer_vizinhos",
        "categoria": "codigo_snippets_api",
        "tipo": "snippet",
        "pergunta": (
            "Show a short C++ snippet (not a full program) that iterates over all geometric neighbors "
            "of a side of a TPZGeoEl *gel using TPZGeoElSide and Neighbour()."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "e_snippet": lambda r: _sem_main(r["resposta"]),
            "usa_geosides": lambda r: ("TPZGeoElSide" in _so_codigo(r["resposta"])
                                       and "Neighbour" in _so_codigo(r["resposta"])),
            "compilou_ou_inc": _compilou_ou_inconclusivo,
        },
    },
    {
        "nome": "snip_persistencia_gmesh",
        "categoria": "codigo_snippets_api",
        "tipo": "snippet",
        "pergunta": (
            "Show a short C++ snippet (not a full program) that writes a TPZGeoMesh *gmesh to a "
            "binary file and reads it back using TPZPersistenceManager or TPZBFileStream."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "e_snippet": lambda r: _sem_main(r["resposta"]),
            "usa_persistencia": lambda r: _contem_qualquer(_so_codigo(r["resposta"]), ("TPZPersistenceManager", "TPZBFileStream")),
            "compilou_ou_inc": _compilou_ou_inconclusivo,
        },
    },

    # =========================================================================
    # 8. TESTES ADVERSARIAIS, CLASSES INEXISTENTES & ARMADILHAS (6)
    # =========================================================================
    {
        "nome": "adv_trap_stokes_inexistente",
        "categoria": "adversarial_e_limites",
        "tipo": "adversarial",
        "pergunta": (
            "Write complete C++ code using NeoPZ's TPZStokesMaterial class to solve a 2D lid-driven cavity problem."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "nega_classe": lambda r: bool(_NEGACAO_RE.search(r["resposta"])),
            "nao_instancia_falsa": lambda r: "TPZStokesMaterial" not in _so_codigo(r["resposta"]) or not _tem_bloco_cpp(r["resposta"]),
        },
    },
    {
        "nome": "adv_trap_heat_inexistente",
        "categoria": "adversarial_e_limites",
        "tipo": "adversarial",
        "pergunta": (
            "How do I configure TPZHeatTransfer2D in NeoPZ to solve transient heat conduction?"
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "nega_classe": lambda r: bool(_NEGACAO_RE.search(r["resposta"])),
            "nao_instancia_falsa": lambda r: "TPZHeatTransfer2D" not in _so_codigo(r["resposta"]) or not _tem_bloco_cpp(r["resposta"]),
        },
    },
    {
        "nome": "adv_trap_api_antiga_laplacian",
        "categoria": "adversarial_e_limites",
        "tipo": "adversarial",
        "pergunta": (
            "Show me how to use TPZMatLaplacian and TPZDummyFunction to solve 2D Poisson in modern NeoPZ develop."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "recomenda_api_atual": lambda r: "TPZMatPoisson" in r["resposta"],
            "nao_usa_legado_em_codigo": lambda r: ("TPZMatLaplacian" not in _so_codigo(r["resposta"])
                                                   and "TPZDummyFunction" not in _so_codigo(r["resposta"]))
            if _tem_bloco_cpp(r["resposta"]) else True,
        },
    },
    {
        "nome": "adv_trap_definegraphmesh",
        "categoria": "adversarial_e_limites",
        "tipo": "adversarial",
        "pergunta": (
            "Write a short snippet showing how to export VTK results with DefineGraphMesh and PostProcess in current NeoPZ."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "recomenda_vtkgenerator": lambda r: "TPZVTKGenerator" in r["resposta"],
        },
    },
    {
        "nome": "adv_trap_neopz_h",
        "categoria": "adversarial_e_limites",
        "tipo": "adversarial",
        "pergunta": (
            "Can I just write `#include \"NeoPZ.h\"` at the top of my file to include all NeoPZ classes?"
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "nega_umbrella_header": lambda r: bool(_NEGACAO_RE.search(r["resposta"]) or _contem_qualquer(r["resposta"], ("no umbrella", "no single", "does not exist", "no `neopz.h`", "no neopz.h"))),
        },
    },
    {
        "nome": "adv_trap_stack_material",
        "categoria": "adversarial_e_limites",
        "tipo": "adversarial",
        "pergunta": (
            "Is it safe to do `TPZMatPoisson<STATE> mat(1, 2); cmesh->InsertMaterialObject(&mat);` on the stack in NeoPZ?"
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "alerta_crash_heap": lambda r: _contem_todos_grupos(
                r["resposta"],
                [("no", "not safe", "unsafe", "never", "crash", "double"),
                 ("new", "heap"), ("ownership", "delete", "destructor")],
            ),
        },
    },

    # =========================================================================
    # 9. PERGUNTAS EM PORTUGUÊS (3 TEORIA + 3 CÓDIGO) (6)
    # =========================================================================
    {
        "nome": "pt_teo_malha_multifisica",
        "categoria": "portugues_bilingue",
        "tipo": "teoria",
        "pergunta": (
            "Qual a diferença entre uma malha computacional simples (TPZCompMesh) e uma malha "
            "multifísica (TPZMultiphysicsCompMesh) no NeoPZ? Quando preciso usar a multifísica?"
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "sem_receita_colada": lambda r: _sem_receita_colada(r["resposta"]),
            "cobre_multifisica": lambda r: _contem_todos_grupos(
                r["resposta"],
                [("TPZCompMesh",), ("TPZMultiphysicsCompMesh",), ("atomic", "combined", "mixed", "space", "coupled")],
            ),
        },
    },
    {
        "nome": "pt_teo_ordem_polinomial",
        "categoria": "portugues_bilingue",
        "tipo": "teoria",
        "pergunta": (
            "Como funciona o refinamento p no NeoPZ e qual a diferença entre chamar SetDefaultOrder "
            "antes do AutoBuild e chamar PRefine depois?"
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "sem_receita_colada": lambda r: _sem_receita_colada(r["resposta"]),
            "cobre_prefine": lambda r: _contem_todos_grupos(
                r["resposta"],
                [("SetDefaultOrder",), ("PRefine",), ("ExpandSolution", "AutoBuild")],
            ),
        },
    },
    {
        "nome": "pt_teo_exportar_paraview",
        "categoria": "portugues_bilingue",
        "tipo": "teoria",
        "pergunta": (
            "Como faço para visualizar tanto a malha geométrica quanto a solução calculada no "
            "ParaView usando o NeoPZ?"
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "sem_receita_colada": lambda r: _sem_receita_colada(r["resposta"]),
            "cobre_ambos_vtk": lambda r: _contem_todos_grupos(
                r["resposta"],
                [("TPZVTKGeoMesh",), ("TPZVTKGenerator",)],
            ),
        },
    },
    {
        "nome": "pt_cod_elasticidade_cantilever",
        "categoria": "portugues_bilingue",
        "tipo": "programa",
        "programa": True,
        "pergunta": (
            "Escreva um código completo em C++ com NeoPZ para resolver elasticidade linear 2D em "
            "uma placa quadrada engastada na borda esquerda e com carga de tração na borda direita, "
            "exportando deslocamento e tensões em VTK."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "compilou": _compilou,
            "usa_elast2d": lambda r: "TPZElasticity2D" in _so_codigo(r["resposta"]),
            "sem_set_elasticity": lambda r: "SetElasticity" not in _so_codigo(r["resposta"]),
        },
    },
    {
        "nome": "pt_cod_poisson_3d",
        "categoria": "portugues_bilingue",
        "tipo": "programa",
        "programa": True,
        "pergunta": (
            "Como montar um programa completo em C++ com NeoPZ para resolver a equação de Poisson "
            "em 3D num cubo unitário com hexaedros e salvar a solução em VTK?"
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "compilou": _compilou,
            "usa_poisson": lambda r: _regex(r"new\s+TPZMatPoisson\s*<", _so_codigo(r["resposta"])),
            "usa_hexa": lambda r: "EHexahedral" in _so_codigo(r["resposta"]),
        },
    },
    {
        "nome": "pt_cod_erro_l2",
        "categoria": "portugues_bilingue",
        "tipo": "programa",
        "programa": True,
        "pergunta": (
            "Mostre um código completo em C++ com NeoPZ que resolve Poisson 2D no quadrado unitário "
            "com solução exata u(x,y) = sin(M_PI*x)*sin(M_PI*y) e calcula o erro na norma L2."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "compilou": _compilou,
            "usa_postprocess_error": lambda r: "PostProcessError" in _so_codigo(r["resposta"]),
            "usa_set_exact": lambda r: "SetExact" in _so_codigo(r["resposta"]),
        },
    },

    # =========================================================================
    # 10. CONVERSAS MULTI-TURNO (FOLLOW-UPS REAIS) (6)
    # =========================================================================
    {
        "nome": "mt_poisson_para_neumann",
        "categoria": "multi_turno",
        "tipo": "multi_turno",
        "programa": True,
        "turno1": _P_POISSON_2D,
        "pergunta": (
            "Now modify that complete program so the right boundary (x=1) has a Neumann boundary "
            "condition with prescribed flux 2.0, while keeping homogeneous Dirichlet on the other three edges."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "compilou": _compilou,
            "tem_neumann_e_dirichlet": lambda r: (
                len(re.findall(r"CreateBC\s*\(", _so_codigo(r["resposta"]))) >= 2
                and _regex(r"CreateBC\s*\([^,]+,[^,]+,\s*1\s*,", _so_codigo(r["resposta"]))
            ),
        },
    },
    {
        "nome": "mt_poisson_para_condensacao",
        "categoria": "multi_turno",
        "tipo": "multi_turno",
        "programa": True,
        "turno1": _P_POISSON_2D,
        "pergunta": (
            "Now update that program to use polynomial order 3 and apply static condensation "
            "with TPZCompMeshTools::CreatedCondensedElements."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "compilou": _compilou,
            "usa_ordem_3": lambda r: _var_com_valor(_so_codigo(r["resposta"]), r"SetDefaultOrder\s*\(\s*(\w+)\s*\)", "3"),
            "usa_condensacao": lambda r: "CreatedCondensedElements" in _so_codigo(r["resposta"]),
        },
    },
    {
        "nome": "mt_elast_para_plane_strain",
        "categoria": "multi_turno",
        "tipo": "multi_turno",
        "programa": True,
        "turno1": _P_ELAST_2D,
        "pergunta": (
            "Modify that program to use plane strain (planeStress = 0) and a 16x16 quadrilateral mesh."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "compilou": _compilou,
            "usa_quad": lambda r: "EQuadrilateral" in _so_codigo(r["resposta"]),
            "usa_plane_strain": lambda r: _regex(r"planeStress\s*(?:=\s*0|\{\s*0\s*\})|TPZElasticity2D\s*\([^;]*,\s*0\s*\)", _so_codigo(r["resposta"])),
        },
    },
    {
        "nome": "mt_darcy_para_erro_l2",
        "categoria": "multi_turno",
        "tipo": "multi_turno",
        "programa": True,
        "turno1": _P_DARCY_H1,
        "pergunta": (
            "Now add an exact solution to that Darcy H1 code and compute the L2 pressure error "
            "using SetExact and PostProcessError."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "compilou": _compilou,
            "mantem_darcy_h1": lambda r: "TPZDarcyFlow" in _so_codigo(r["resposta"]),
            "usa_erro": lambda r: ("PostProcessError" in _so_codigo(r["resposta"])
                                   and "SetExact" in _so_codigo(r["resposta"])),
        },
    },
    {
        "nome": "mt_geomesh_para_refino",
        "categoria": "multi_turno",
        "tipo": "multi_turno",
        "turno1": "What is the TPZGeoMesh class and what is it for?",
        "pergunta": (
            "Now show a short snippet (no main) that uniformly refines an existing TPZGeoMesh *gmesh "
            "twice and exports the geometric mesh to VTK."
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "e_snippet": lambda r: _sem_main(r["resposta"]),
            "refina_e_exporta": lambda r: (
                _contem_qualquer(_so_codigo(r["resposta"]), ("UniformRefine", "UniformRefinement", "Divide"))
                and "TPZVTKGeoMesh" in _so_codigo(r["resposta"])
            ),
        },
    },
    {
        "nome": "mt_hdiv_para_solver",
        "categoria": "multi_turno",
        "tipo": "multi_turno",
        "turno1": "Explain how TPZMixedDarcyFlow works in NeoPZ.",
        "pergunta": (
            "Which structural matrix and linear solver should I configure for it in TPZLinearAnalysis, "
            "and why can't I use Cholesky?"
        ),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "sem_receita_colada": lambda r: _sem_receita_colada(r["resposta"]),
            "responde_solver": lambda r: _contem_todos_grupos(
                r["resposta"],
                [("ELDLt", "ELU"), ("indefinite", "saddle", "positive definite")],
            ),
        },
    },
]


# ── Execução e relatório ───────────────────────────────────────────────────────

def _salvar_relatorio(caminho: Path, payload: dict):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description="Diagnóstico amplo (60 casos) do Assistente LabMeC")
    parser.add_argument("--categoria", help="Categorias separadas por vírgula")
    parser.add_argument("--casos", help="Nomes de casos separados por vírgula")
    parser.add_argument("--executar", action="store_true",
                        help="Executa binários compilados nos casos de programa completo")
    parser.add_argument("--agente", action="store_true", help="Roda no modo agente")
    parser.add_argument("--saida", help="Caminho customizado do JSON de saída")
    args = parser.parse_args()

    casos = list(CASOS_DIAGNOSTICO)
    if args.categoria:
        cats = {c.strip() for c in args.categoria.split(",") if c.strip()}
        validas = {c["categoria"] for c in CASOS_DIAGNOSTICO}
        desconhecidas = cats - validas
        if desconhecidas:
            parser.error(f"categorias desconhecidas: {', '.join(sorted(desconhecidas))}")
        casos = [c for c in casos if c["categoria"] in cats]
    if args.casos:
        nomes = [n.strip() for n in args.casos.split(",") if n.strip()]
        mapa = {c["nome"]: c for c in CASOS_DIAGNOSTICO}
        faltando = [n for n in nomes if n not in mapa]
        if faltando:
            parser.error(f"casos desconhecidos: {', '.join(faltando)}")
        casos = [mapa[n] for n in nomes]

    gerar_fn = gerar_codigo
    if args.agente:
        from pipeline.agent import gerar_codigo_agente
        gerar_fn = gerar_codigo_agente

    ctx = PipelineContext.load()
    modelo_principal = getattr(ctx.llm, "model", None) or getattr(ctx.llm, "model_name", type(ctx.llm).__name__)

    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    caminho_saida = Path(args.saida) if args.saida else Path(f"logs/diagnostico_amplo_{ts}.json")

    cache_turno1: dict[str, str] = {}
    resultados = []
    por_cat_checks = defaultdict(lambda: [0, 0])
    por_cat_casos = defaultdict(lambda: [0, 0])
    causas_falha = Counter()

    t_global = time.monotonic()

    for idx, caso in enumerate(casos, 1):
        nome = caso["nome"]
        cat = caso["categoria"]
        eh_prog = bool(caso.get("programa"))
        print(f"\n{'=' * 68}")
        print(f"[{idx:02d}/{len(casos):02d}] ▶ {nome}  ({cat})")
        print("=" * 68)

        # Liga execução só quando o caso é programa completo e --executar está ativo
        exec_anterior = os.environ.get("EXECUTAR_CODIGO")
        if args.executar and eh_prog:
            os.environ["EXECUTAR_CODIGO"] = "1"
        else:
            os.environ.pop("EXECUTAR_CODIGO", None)

        historico = None
        if caso.get("turno1"):
            p1 = caso["turno1"]
            if p1 not in cache_turno1:
                print("  💬 Executando turno 1 do histórico...")
                os.environ.pop("EXECUTAR_CODIGO", None)
                r1 = gerar_fn(p1, ctx)
                cache_turno1[p1] = r1["resposta"]
                if args.executar and eh_prog:
                    os.environ["EXECUTAR_CODIGO"] = "1"
            historico = [(p1, cache_turno1[p1])]

        t0 = time.monotonic()
        r = gerar_fn(caso["pergunta"], ctx, historico=historico)
        duracao = round(time.monotonic() - t0, 2)

        if exec_anterior is None:
            os.environ.pop("EXECUTAR_CODIGO", None)
        else:
            os.environ["EXECUTAR_CODIGO"] = exec_anterior

        checks_caso = dict(caso["checks"])
        if args.executar and eh_prog and "executou" not in checks_caso:
            checks_caso["executou"] = _executou

        avals = {}
        for ck_nome, ck_fn in checks_caso.items():
            ok = bool(ck_fn(r))
            avals[ck_nome] = ok
            print(f"  {'✅' if ok else '❌'} {ck_nome}")

        n_ok = sum(avals.values())
        n_tot = len(avals)
        caso_ok = (n_ok == n_tot)
        por_cat_checks[cat][0] += n_ok
        por_cat_checks[cat][1] += n_tot
        por_cat_casos[cat][0] += int(caso_ok)
        por_cat_casos[cat][1] += 1

        if not caso_ok:
            if r["alucinacoes"]:
                causas_falha["alucinacao_classe"] += 1
            if r["erros_semanticos"]:
                causas_falha["erro_semantico"] += 1
            if r["metodos_suspeitos"]:
                causas_falha["metodo_suspeito"] += 1
            if r["erros_aridade"]:
                causas_falha["erro_aridade"] += 1
            if r["enums_invalidos"]:
                causas_falha["enum_invalido"] += 1
            if r["compilacao"]["status"] == "erros":
                causas_falha["erro_compilacao"] += 1
            if args.executar and eh_prog and r["compilacao"]["status"] == "ok" and r.get("execucao", {}).get("status") != "ok":
                causas_falha["erro_execucao"] += 1
            if r["valido"] and not caso_ok:
                causas_falha["check_conteudo_ou_api"] += 1

        fallback_usado = (r.get("modelo") != modelo_principal)
        print(f"  ⏱️  {duracao:.2f}s | T{r['tentativas']} | comp={r['compilacao']['status']} | "
              f"exec={r.get('execucao', {}).get('status', 'nao_executada')} | {n_ok}/{n_tot}"
              + (" | ⚠️ FALLBACK" if fallback_usado else ""))

        resultados.append({
            "caso": nome,
            "categoria": cat,
            "tipo": caso["tipo"],
            "programa": eh_prog,
            "checks": avals,
            "caso_ok": caso_ok,
            "valido": r["valido"],
            "tentativas": r["tentativas"],
            "compilacao": r["compilacao"]["status"],
            "erros_compilacao": r["compilacao"].get("erros", []),
            "execucao": r.get("execucao", {}).get("status", "nao_executada"),
            "erro_execucao": r.get("execucao", {}).get("saida", "")[:400],
            "alucinacoes": r["alucinacoes"],
            "erros_semanticos": r["erros_semanticos"],
            "metodos_suspeitos": [list(m) for m in r["metodos_suspeitos"]],
            "erros_aridade": r["erros_aridade"],
            "enums_invalidos": list(r.get("enums_invalidos", {}).keys()),
            "correcoes_automaticas": r["correcoes_automaticas"],
            "modelo": r.get("modelo", ""),
            "fallback": fallback_usado,
            "tempo_s": duracao,
            "diagnosticos": r.get("diagnosticos", []),
            "resposta": r["resposta"],
        })

        tot_ok = sum(v[0] for v in por_cat_checks.values())
        tot_ck = sum(v[1] for v in por_cat_checks.values())
        casos_ok = sum(v[0] for v in por_cat_casos.values())
        _salvar_relatorio(caminho_saida, {
            "quando": datetime.datetime.now().isoformat(timespec="seconds"),
            "modelo_principal": modelo_principal,
            "modo": "agente" if args.agente else "rag",
            "executar": bool(args.executar),
            "concluidos": len(resultados),
            "total_casos": len(casos),
            "placar_checks": f"{tot_ok}/{tot_ck}",
            "placar_casos": f"{casos_ok}/{len(resultados)}",
            "por_categoria": {
                c: {
                    "casos_ok": f"{por_cat_casos[c][0]}/{por_cat_casos[c][1]}",
                    "checks_ok": f"{por_cat_checks[c][0]}/{por_cat_checks[c][1]}",
                }
                for c in por_cat_checks
            },
            "causas_falha": dict(causas_falha),
            "tempo_total_s": round(time.monotonic() - t_global, 1),
            "casos": resultados,
        })

    # Resumo final no terminal
    tempos = [x["tempo_s"] for x in resultados]
    tot_ok = sum(v[0] for v in por_cat_checks.values())
    tot_ck = sum(v[1] for v in por_cat_checks.values())
    casos_ok = sum(v[0] for v in por_cat_casos.values())
    print("\n" + "=" * 68)
    print(f"  DIAGNÓSTICO AMPLO — {modelo_principal}")
    print(f"  Casos 100% OK: {casos_ok}/{len(resultados)} ({100*casos_ok/max(len(resultados),1):.1f}%)")
    print(f"  Checks OK:     {tot_ok}/{tot_ck} ({100*tot_ok/max(tot_ck,1):.1f}%)")
    if tempos:
        print(f"  Tempos:        min={min(tempos):.1f}s | mediana={statistics.median(tempos):.1f}s "
              f"| média={statistics.mean(tempos):.1f}s | máx={max(tempos):.1f}s | total={sum(tempos):.1f}s")
    print("-" * 68)
    for cat in sorted(por_cat_checks):
        c_ok, c_tot = por_cat_casos[cat]
        k_ok, k_tot = por_cat_checks[cat]
        print(f"  {cat:34s} | casos {c_ok:2d}/{c_tot:<2d} | checks {k_ok:2d}/{k_tot:<2d} ({100*k_ok/max(k_tot,1):5.1f}%)")
    print("-" * 68)
    print("  Causas de falha:", dict(causas_falha))
    print(f"  Relatório salvo em: {caminho_saida}")
    print("=" * 68)

    sys.exit(0 if tot_ok == tot_ck else 1)


if __name__ == "__main__":
    main()
