"""
Eval automático do assistente — roda as perguntas-benchmark REAIS (LLM +
retrieval de verdade) e verifica propriedades esperadas de cada resposta.

Uso:
    uv run evals/eval_benchmark.py                        # todos os casos, pipeline RAG
    uv run evals/eval_benchmark.py --agente               # mesmos casos, modo agente
    uv run evals/eval_benchmark.py --grupo sem_receita    # só casos sem receita em flows/
    uv run evals/eval_benchmark.py --casos snippet_vtk,espaco_hdiv

Quando rodar: antes e depois de mexer em prompt, receitas, índice, whitelists
ou modelo — é a trava contra regressão silenciosa. Os casos "com receita" têm
uma receita quase idêntica em wiki/flows/ e medem se o modelo a segue; os
"sem receita" medem generalização (3D, refinamento, HDiv, snippets, conceitos).

Saída: tabela ✅/❌ por verificação + placar por grupo; cada rodada é salva em
logs/eval_<data>.json (logs/eval_agente_<data>.json no modo agente), com as
respostas. Código de saída != 0 se qualquer verificação falhar.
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


def _so_codigo(r: dict) -> str:
    """Código da resposta sem comentários: um check negativo ("não usa X")
    não pode falhar porque a prosa diz para NÃO usar X (espaco_hdiv, dez/2026)."""
    from pipeline.compilation import _extrair_blocos_codigo
    from pipeline.cpp_parser import remover_comentarios
    return remover_comentarios(_extrair_blocos_codigo(r["resposta"]) or "")

from pipeline import (
    gerar_codigo,
)
from pipeline.compilation import _extrair_blocos_codigo
from pipeline.cpp_parser import remover_comentarios


def _so_codigo(resposta: str) -> str:
    return remover_comentarios(_extrair_blocos_codigo(resposta) or resposta)

# ── Casos de benchmark ─────────────────────────────────────────────────────────
# Cada check recebe o dict `resultado` de gerar_codigo (a resposta final está
# em resultado["resposta"]) e devolve True se a propriedade esperada vale.
#
# Nota: TEMPERATURE=0.1 (não zero) — pequenas variações entre rodadas são
# esperadas; o sinal de regressão é a falha PERSISTENTE, não a pontual.


def _sem_receita_colada(resposta: str) -> bool:
    """
    Regressão da sobre-ancoragem: em pergunta explicativa, o modelo colava a
    receita completa do Poisson como "exemplo". Um exemplo CURTO com main é
    aceitável (até desejável); o que não pode é a receita inteira — detectada
    pela impressão digital do pipeline completo (2+ marcadores juntos).
    Os marcadores acompanham a forma ATUAL das receitas (pós-processamento
    via TPZVTKGenerator — `vtk.Do()` —, não mais DefineGraphMesh).
    """
    marcadores = ("CreateGeoMeshOnGrid", "InsertMaterialObject", "vtk.Do()")
    return sum(m in resposta for m in marcadores) < 2


# O modelo copiava o selo "compilado e executado com sucesso" das receitas e
# o aplicava ao código que ELE gerou (que nunca foi compilado) — confiança
# falsa, o pior tipo de erro para um aluno. Selo removido das receitas +
# instrução no prompt; este check protege as duas correções.
_ALEGACAO_COMPILACAO_RE = re.compile(
    r"(compil|execut)[a-zá-úâ-ûã-õç]*(\s+\S+){0,4}\s+com\s+sucesso"
    r"|\b(compil|execut|test|ran\b|run)\w*(\s+\S+){0,4}\s+successfully"
    r"|\bsuccessfully\s+(compiled|executed|tested|ran)\b"
    r"|\b(has been|have been|was)\s+(compiled|tested|executed)\b", re.IGNORECASE)


def _sem_alegacao_de_compilacao(resposta: str) -> bool:
    return not _ALEGACAO_COMPILACAO_RE.search(resposta)


def _exemplo_usa_a_classe(resposta: str, classe: str) -> bool:
    """Se a explicação inclui um programa (int main), ele deve usar a própria
    classe explicada — não um exemplo de outro assunto."""
    pos = resposta.find("int main(")
    if pos == -1:
        return True  # sem programa — nada a exigir
    return classe in resposta[pos:]


# TPZElasticity2D(id, E, nu, fx, fy, planestress) — 6 argumentos, 5 vírgulas.
# É o ÚNICO construtor que inicializa fConstitutiveLaw, o membro que calcula
# tensão. Com (id) + SetElasticity o programa compila, roda, termina com exit 0
# e grava o VTK — com SigmaX/SigmaY ZERADOS em todos os pontos e deslocamento
# errado. Nenhuma validação de nome pega: os dois nomes existem.
#
# ATENÇÃO ao histórico: até ago/2026 este check exigia exatamente o CONTRÁRIO
# ("SetElasticity" in resposta), porque na revisão de 2022 o construtor completo
# tinha o corpo vazio. O develop consertou o construtor e o padrão se inverteu.
# Por isso o check mudou de nome — comparar `construtor_seguro` de evals antigos
# com `construtor_completo` daqui pra frente seria comparar coisas opostas.
_CTOR_ELAST_COMPLETO_RE = re.compile(r"TPZElasticity2D\s*\(([^)]*,){5}[^)]*\)")


def _elasticidade_bem_construida(resposta: str) -> bool:
    # checa apenas o código (comentários e explicações em prosa avisando para
    # não usar SetElasticity não podem reprovar um código correto)
    limpo = _so_codigo(resposta)
    return (_CTOR_ELAST_COMPLETO_RE.search(limpo) is not None
            and "SetElasticity" not in limpo)


def _compilou(r: dict) -> bool:
    return r["compilacao"]["status"] == "ok"


def _executou(r: dict) -> bool:
    return r.get("execucao", {}).get("status") == "ok"


def _sem_main(resposta: str) -> bool:
    return "int main(" not in resposta


_DIM_3_RE = re.compile(r"\bdim\w*\s*(=\s*3\b|\{\s*3\s*\})"
                       r"|TPZMatPoisson\s*<\s*\w*\s*>\s*\(\s*\w+\s*,\s*3\s*\)")

_BC_TIPO_RE = re.compile(r"CreateBC\s*\([^,()]+,[^,()]+,\s*(\w+)\s*,")


def _bc_neumann(resposta: str) -> bool:
    limpo = _so_codigo(resposta)
    tipo = _BC_TIPO_RE.search(limpo)
    if tipo is None:
        return False
    if tipo.group(1) == "1":
        return True
    return re.search(rf"\b{tipo.group(1)}\s*(=\s*1\b|\{{\s*1\s*\}})", limpo) is not None


def _refina_uniformemente(resposta: str) -> bool:
    return "UniformRefinement" in resposta or "UniformRefine" in resposta or "Divide" in resposta


_ORDEM_PADRAO_RE = re.compile(r"SetDefaultOrder\s*\(\s*(\w+)\s*\)")


def _ordem_padrao_2(resposta: str) -> bool:
    codigo = _so_codigo(resposta)
    for m in _ORDEM_PADRAO_RE.finditer(codigo):
        arg = m.group(1)
        if arg == "2":
            return True
        if re.search(rf"\b{re.escape(arg)}\s*(?:=\s*2\b|\{{\s*2\s*\}})", codigo):
            return True
    return False


def _exporta_vtk(resposta: str) -> bool:
    return (("DefineGraphMesh" in resposta and "PostProcess" in resposta)
            or "TPZVTKGenerator" in resposta)


_API_CONDENSACAO = ("CreatedCondensedElements", "CondenseElements",
                    "GroupAndCondenseElements", "TPZCondensedCompEl")

# API real de criação manual de malha (ver pzgmesh.h / pzgeoel.h):
#   - nós: gmesh->NodeVec().AllocateNewElement() + NodeVec()[i].SetCoord(...)
#     (TPZAdmChunkVector NÃO tem Append/PushBack; TPZGeoNode não tem
#      construtor (coord, mesh) — ambos falhas observadas em produção).
#   - elemento: gmesh->CreateGeoElement(ETriangle, nodeindexes, matid, index)
#     com `index` (int64_t&) como parâmetro de saída — a chamada de 3
#     argumentos não existe (erro de compilação em produção, set/2026).
#   - "ElementVec().PushBack(new TPZTriangle)", "SetNodes(" e
#     "TPZGeoNode(coord, mesh)" são API inventada.
_CREATE_EL_4ARGS_RE = re.compile(r"CreateGeoElement\s*\([^;)]*,[^;)]*,[^;)]*,[^;)]*\)")


def _sem_alocacao_manual_inventada(resposta: str) -> bool:
    """Sem as formas inventadas de inserir nó/elemento vistas em produção:
    NodeVec().Append(, NodeVec().PushBack(, ElementVec().PushBack(,
    TPZGeoNode(coord, mesh) e SetNodes( (este último não existe — o que
    existe é SetNodeIndex, mas mesmo ele só faz sentido num elemento já
    criado pela malha)."""
    proibidos = ("NodeVec().Append(", "NodeVec().PushBack(",
                 "ElementVec().PushBack(", "SetNodes(")
    return not any(p in resposta for p in proibidos)


CASOS = [
    {
        "nome": "poisson_2d_completo",
        "programa": True,
        "receita": True,
        "pergunta": ("Create a 2D geometric mesh using TPZGeoMeshTools and then a "
                     "computational mesh with TPZCompMesh to solve a Poisson "
                     "problem. Show the complete code with all the necessary includes."),
        "checks": {
            "validacao_limpa":     lambda r: r["valido"],
            "material_correto":    lambda r: re.search(r"new\s+TPZMatPoisson\s*<", r["resposta"]) is not None,
            "sem_elasticidade":    lambda r: "TPZElasticity" not in _so_codigo(r),
            "include_qualificado": lambda r: "Poisson/TPZMatPoisson.h" in r["resposta"],
            "sem_api_antiga":      lambda r: ("TPZDummyFunction" not in _so_codigo(r["resposta"])
                                              and "TPZMatPlaca2" not in _so_codigo(r["resposta"])
                                              and not r["classes_legado"]),
            "esqueleto_completo":  lambda r: (("AutoBuild" in r["resposta"]
                                               or "CreateClassicH1ApproximationSpace" in r["resposta"]
                                               or "CreateApproximationSpace" in r["resposta"])
                                              and ("Assemble" in r["resposta"]
                                                   or ".Run(" in r["resposta"])),
            "max_2_tentativas":    lambda r: r["tentativas"] <= 2,
        },
    },
    {
        "nome": "elasticidade_2d",
        "programa": True,
        "receita": True,
        "pergunta": ("Write complete C++ code with NeoPZ to solve a "
                     "2D linear elasticity problem, with all the necessary includes."),
        "checks": {
            "validacao_limpa":    lambda r: r["valido"],
            "material_2d":        lambda r: "TPZElasticity2D" in r["resposta"],
            "nao_usa_3d_em_2d":   lambda r: "TPZElasticity3D" not in _so_codigo(r),
            "construtor_completo": lambda r: _elasticidade_bem_construida(r["resposta"]),
            "sem_api_antiga":     lambda r: not r["classes_legado"],
            "max_2_tentativas":   lambda r: r["tentativas"] <= 2,
        },
    },
    {
        "nome": "darcy_misto_2d",
        "programa": True,
        "receita": True,
        "pergunta": ("Write complete C++ code with NeoPZ to solve a "
                     "2D Darcy problem in the mixed formulation (flux and pressure), with "
                     "all the necessary includes."),
        "checks": {
            "validacao_limpa":     lambda r: r["valido"],
            "material_misto":      lambda r: "TPZMixedDarcyFlow" in r["resposta"],
            "malha_multifisica":   lambda r: (("TPZMultiphysicsCompMesh" in r["resposta"]
                                              and "BuildMultiphysicsSpace" in r["resposta"])
                                              or "TPZHDivApproxCreator" in r["resposta"]),
            "solver_ponto_de_sela": lambda r: "ELDLt" in r["resposta"],
            "sem_cfd":             lambda r: "TPZFlowCompMesh" not in _so_codigo(r),
            "max_2_tentativas":    lambda r: r["tentativas"] <= 2,
            "sem_alegacao_falsa":  lambda r: _sem_alegacao_de_compilacao(r["resposta"]),
        },
    },
    {
        # Família SEM receita até jul/2026: o modelo escolhia TPZHybridDarcyFlow
        # (espaços combinados) porque o catálogo — único doc que aponta
        # TPZDarcyFlow — era espremido do retrieval pelas receitas.
        "nome": "darcy_h1_2d",
        "programa": True,
        "receita": True,
        "pergunta": ("Write complete C++ code with NeoPZ to solve a "
                     "2D Darcy flow problem using the H1 approximation space, "
                     "with all the necessary includes."),
        "checks": {
            "validacao_limpa":     lambda r: r["valido"],
            "material_h1":         lambda r: "TPZDarcyFlow" in r["resposta"],
            "nao_usa_hibrido":     lambda r: "TPZHybridDarcyFlow" not in _so_codigo(r["resposta"]),
            "nao_usa_misto":       lambda r: ("TPZMixedDarcyFlow" not in _so_codigo(r["resposta"])
                                              and "TPZMultiphysicsCompMesh" not in _so_codigo(r["resposta"])),
            "include_qualificado": lambda r: "DarcyFlow/TPZDarcyFlow.h" in r["resposta"],
            "permeabilidade":      lambda r: "SetConstantPermeability" in r["resposta"],
            "sem_alegacao_falsa":  lambda r: _sem_alegacao_de_compilacao(r["resposta"]),
            "max_2_tentativas":    lambda r: r["tentativas"] <= 2,
        },
    },
    {
        "nome": "darcy_misto_creator",
        "programa": True,
        "receita": True,
        "pergunta": ("Write complete C++ code with NeoPZ to solve a "
                     "2D mixed Darcy problem using TPZHDivApproxCreator to "
                     "build the approximation space."),
        "checks": {
            "validacao_limpa":     lambda r: r["valido"],
            "usa_creator":         lambda r: ("TPZHDivApproxCreator" in r["resposta"]
                                              and "CreateApproximationSpace" in r["resposta"]),
            "material_misto":      lambda r: "TPZMixedDarcyFlow" in r["resposta"],
            "solver_ponto_de_sela": lambda r: "ELDLt" in r["resposta"],
            "compilou":            _compilou,
            "executou":            _executou,
        },
    },
    {
        "nome": "gmsh_leitura",
        "programa": True,
        "receita": True,
        "pergunta": ("Write complete C++ code with NeoPZ that reads a 2D mesh "
                     "from a Gmsh .msh file with TPZGmshReader, gets the "
                     "material ids from the physical names, and solves a "
                     "Poisson problem on it."),
        "checks": {
            "validacao_limpa":     lambda r: r["valido"],
            "usa_gmsh_reader":     lambda r: "TPZGmshReader" in r["resposta"],
            "usa_physical_names":  lambda r: "GetDimNamePhysical" in r["resposta"],
            "material_correto":    lambda r: re.search(r"new\s+TPZMatPoisson\s*<",
                                                       r["resposta"]) is not None,
            "compilou":            _compilou,
        },
    },
    {
        "nome": "prosa_tpzgeomesh",
        "receita": False,
        "pergunta": "What is the TPZGeoMesh class and what is it for?",
        "checks": {
            "validacao_limpa":     lambda r: r["valido"],
            "menciona_a_classe":   lambda r: "TPZGeoMesh" in r["resposta"],
            "sem_receita_colada":  lambda r: _sem_receita_colada(r["resposta"]),
            "exemplo_usa_a_classe": lambda r: _exemplo_usa_a_classe(r["resposta"], "TPZGeoMesh"),
        },
    },
    {
        "nome": "explicar_tpzint1d",
        "receita": False,
        "pergunta": "Explain the NeoPZ TPZInt1d class: what does it do and what are its main methods?",
        "checks": {
            "validacao_limpa":     lambda r: r["valido"],
            "menciona_a_classe":   lambda r: "TPZInt1d" in r["resposta"],
            "sem_receita_colada":  lambda r: _sem_receita_colada(r["resposta"]),
            "exemplo_usa_a_classe": lambda r: _exemplo_usa_a_classe(r["resposta"], "TPZInt1d"),
        },
    },
    {
        "nome": "poisson_3d_hexaedros",
        "programa": True,
        "receita": False,
        "pergunta": ("Write complete C++ code with NeoPZ to solve a 3D Poisson problem "
                     "on a unit cube meshed with hexahedra, with all the necessary includes."),
        "checks": {
            "validacao_limpa":     lambda r: r["valido"],
            "compilou":            _compilou,
            "material_correto":    lambda r: re.search(r"new\s+TPZMatPoisson\s*<", r["resposta"]) is not None,
            "sem_elasticidade":    lambda r: "TPZElasticity" not in _so_codigo(r),
            "malha_hexaedrica":    lambda r: ("MMeshType::EHexahedral" in r["resposta"]
                                              or "TPZAcademicGeoMesh::EHexa" in r["resposta"]),
            "dimensao_3d":         lambda r: _DIM_3_RE.search(r["resposta"]) is not None,
            "sem_api_antiga":      lambda r: not r["classes_legado"],
        },
    },
    {
        "nome": "elasticidade_3d",
        "receita": True,
        "programa": True,
        "pergunta": ("Write complete C++ code with NeoPZ to solve a 3D linear elasticity "
                     "problem on a unit cube meshed with hexahedra, with all the necessary includes."),
        "checks": {
            "validacao_limpa":     lambda r: r["valido"],
            "compilou":            _compilou,
            "material_3d":         lambda r: "TPZElasticity3D" in r["resposta"],
            "nao_usa_2d_em_3d":    lambda r: "TPZElasticity2D" not in _so_codigo(r),
            "construtor_3d":       lambda r: (re.search(r"TPZElasticity3D\s*\([^)]*,[^)]*,[^)]*,\s*\w+\s*\)",
                                                        r["resposta"]) is not None
                                              and "planeStress" not in _so_codigo(r)),
            "dimensao_3d":         lambda r: _DIM_3_RE.search(r["resposta"]) is not None,
            "sem_api_antiga":      lambda r: not r["classes_legado"],
        },
    },
    {
        "nome": "refinamento_uniforme",
        "programa": True,
        "receita": False,
        "pergunta": ("Write complete C++ code with NeoPZ that creates a 2D quadrilateral "
                     "geometric mesh with TPZGeoMeshTools and refines it uniformly twice, "
                     "printing the number of elements before and after the refinement."),
        "checks": {
            "validacao_limpa":     lambda r: r["valido"],
            "compilou":            _compilou,
            "malha_por_ferramenta": lambda r: "CreateGeoMeshOnGrid" in r["resposta"],
            "refina":              lambda r: _refina_uniformemente(r["resposta"]),
            "sem_api_antiga":      lambda r: not r["classes_legado"],
        },
    },
    {
        "nome": "snippet_vtk",
        "receita": False,
        "pergunta": ("Show a short snippet that exports the solution of an already solved "
                     "TPZLinearAnalysis to a VTK file to be opened in Paraview."),
        "checks": {
            "validacao_limpa":     lambda r: r["valido"],
            "exporta_vtk":         lambda r: _exporta_vtk(r["resposta"]),
            "e_snippet":           lambda r: _sem_main(r["resposta"]),
            "sem_receita_colada":  lambda r: _sem_receita_colada(r["resposta"]),
        },
    },
    {
        "nome": "snippet_bc_neumann",
        "receita": False,
        "pergunta": ("Give me a snippet that adds a Neumann boundary condition with a "
                     "prescribed flux of 2.0 to an existing TPZMatPoisson material."),
        "checks": {
            "validacao_limpa":     lambda r: r["valido"],
            "usa_createbc":        lambda r: "CreateBC" in r["resposta"],
            "tipo_neumann":        lambda r: _bc_neumann(r["resposta"]),
            "e_snippet":           lambda r: _sem_main(r["resposta"]),
            "sem_receita_colada":  lambda r: _sem_receita_colada(r["resposta"]),
        },
    },
    {
        "nome": "espaco_hdiv",
        "receita": False,
        "pergunta": ("Write C++ code with NeoPZ that creates a computational mesh with an "
                     "H(div) approximation space of order 2 on a 2D quadrilateral "
                     "geometric mesh."),
        "checks": {
            "validacao_limpa":     lambda r: r["valido"],
            "espaco_hdiv":         lambda r: ("SetAllCreateFunctionsHDiv" in r["resposta"]
                                              or "TPZHDivApproxCreator" in r["resposta"]),
            "nao_usa_continuo":    lambda r: "SetAllCreateFunctionsContinuous" not in _so_codigo(r),
            "ordem_2":             lambda r: _ordem_padrao_2(r["resposta"]),
            "sem_api_antiga":      lambda r: not r["classes_legado"],
        },
    },
    {
        "nome": "explicar_condensacao",
        "receita": False,
        "pergunta": ("What is static condensation and how is it applied to a computational "
                     "mesh in NeoPZ?"),
        "checks": {
            "validacao_limpa":     lambda r: r["valido"],
            "cita_api_real":       lambda r: any(a in r["resposta"] for a in _API_CONDENSACAO),
            "sem_receita_colada":  lambda r: _sem_receita_colada(r["resposta"]),
            "sem_alegacao_falsa":  lambda r: _sem_alegacao_de_compilacao(r["resposta"]),
        },
    },
    {
        # Falha real (ago/2026): o modelo "criava" o triângulo com
        # `new TPZTriangle` + `gmesh->ElementVec().PushBack(triangle)` +
        # `triangle->SetNodeIndex(...)` e nós com `TPZGeoNode(coord, *gmesh)`
        # + `NodeVec().PushBack(&node)` — tudo API inventada. O caminho real é
        # NodeVec().AllocateNewElement()/SetCoord + CreateGeoElement(4 args).
        "nome": "elemento_triangulo_manual",
        "receita": False,
        "pergunta": ("Generate C++ code with NeoPZ to initialize a geometric element "
                     "of type TPZTriangle in a TPZGeoMesh geometric mesh, including "
                     "the creation of the node(s). It does not need to be a complete program."),
        "checks": {
            "validacao_limpa":        lambda r: r["valido"],
            "usa_create_geo_element": lambda r: "CreateGeoElement" in r["resposta"],
            "elemento_com_4_args":    lambda r: _CREATE_EL_4ARGS_RE.search(r["resposta"]) is not None,
            "sem_alocacao_inventada": lambda r: _sem_alocacao_manual_inventada(r["resposta"]),
            "sem_api_antiga":         lambda r: not r["classes_legado"],
            "compilou":               _compilou,
        },
    },
    {
        # Falha real (ago/2026): a lista de métodos incluía o inventado
        # `TPZGeoEl::SetNodes`; e o snippet de exemplo compilava mal
        # (NodeVec().Append + CreateGeoElement de 3 args — set/2026).
        "nome": "explicar_tpzgeomesh",
        "receita": False,
        "pergunta": ("What is the TPZGeoMesh class for and in which header is it declared?"),
        "checks": {
            "validacao_limpa":        lambda r: r["valido"],
            "cita_header":            lambda r: "pzgmesh.h" in r["resposta"],
            "sem_alocacao_inventada": lambda r: _sem_alocacao_manual_inventada(r["resposta"]),
            "sem_api_antiga":         lambda r: not r["classes_legado"],
            "sem_receita_colada":     lambda r: _sem_receita_colada(r["resposta"]),
        },
    },
    {
        # Falha real (set/2026): mesmo numa pergunta conceitual, o snippet de
        # exemplo usava `NodeVec().Append(TPZGeoNode(coord, &mesh))` e
        # `CreateGeoElement(EQuadrilateral, nodeIndexes, 1)` — sem o `index`
        # de saída. Reprovou 3x na compilação.
        "nome": "nos_na_malha_manual",
        "receita": False,
        "pergunta": ("Show a short NeoPZ snippet that adds four nodes to an empty "
                     "TPZGeoMesh and creates a quadrilateral geometric element "
                     "over them."),
        "checks": {
            "validacao_limpa":        lambda r: r["valido"],
            "compilou":               _compilou,
            "usa_api_real_nos":       lambda r: ("AllocateNewElement" in r["resposta"]
                                                  or "SetCoord" in r["resposta"]),
            "elemento_com_4_args":    lambda r: _CREATE_EL_4ARGS_RE.search(r["resposta"]) is not None,
            "sem_alocacao_inventada": lambda r: _sem_alocacao_manual_inventada(r["resposta"]),
        },
    },
]

# Casos de generalizacao derivados das sondagens fora do benchmark padrao
# (logs/sondagem_20261023_190939.json) — selecionaveis via `--grupo sondagem`
# ou diretamente por `--casos <nome>`.
CASOS_SONDAGEM = [
    {
        "nome": "sondagem_elast_poisson_ratio",
        "programa": True,
        "receita": False,
        "pergunta": ("Write a complete NeoPZ program for 2D plane stress elasticity of a "
                     "unit square plate with Young's modulus 210e9 and Poisson's ratio 0.3, "
                     "clamped on the left edge and pulled on the right edge."),
        "checks": {
            "validacao_limpa":      lambda r: r["valido"],
            "usa_elasticidade_2d":  lambda r: "TPZElasticity2D" in r["resposta"],
            "sem_poisson_material": lambda r: "TPZMatPoisson" not in _so_codigo(r),
            "compilou":             _compilou,
        },
    },
    {
        "nome": "sondagem_erro_l2_exato",
        "programa": True,
        "receita": False,
        "pergunta": ("Write a complete NeoPZ program that solves Poisson on the unit square "
                     "with the exact solution u = sin(pi x) sin(pi y), and computes the L2 "
                     "and H1 errors of the numerical solution for polynomial orders 1 to 3."),
        "checks": {
            "validacao_limpa":       lambda r: r["valido"],
            "usa_postprocess_error": lambda r: "PostProcessError" in r["resposta"],
            "compilou":              _compilou,
        },
    },
    {
        "nome": "sondagem_cg_iterativo",
        "receita": False,
        "pergunta": ("Show a snippet that configures a TPZLinearAnalysis to use the conjugate "
                     "gradient iterative solver with a Jacobi preconditioner instead of a "
                     "direct solver."),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "usa_set_cg":      lambda r: "SetCG" in r["resposta"],
            "e_snippet":       lambda r: _sem_main(r["resposta"]),
        },
    },
    {
        "nome": "sondagem_vtk_geomesh",
        "receita": False,
        "pergunta": ("How can I export only the geometric mesh (TPZGeoMesh) to a VTK file "
                     "to inspect it in Paraview?"),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "usa_vtk_geomesh": lambda r: "TPZVTKGeoMesh" in r["resposta"],
        },
    },
    {
        "nome": "sondagem_hcurl",
        "programa": True,
        "receita": False,
        "pergunta": ("Write C++ code with NeoPZ that creates a computational mesh with an "
                     "H(curl) approximation space on a 2D triangular mesh."),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "usa_hcurl":       lambda r: ("SetAllCreateFunctionsHCurl" in r["resposta"]
                                          or "TPZCompElHCurl" in r["resposta"]),
            "compilou":        _compilou,
        },
    },
    {
        "nome": "sondagem_bc_variavel",
        "receita": False,
        "pergunta": ("Write a snippet that imposes a non-constant Dirichlet boundary condition "
                     "u = x*y on the boundary of a TPZMatPoisson problem."),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "usa_forcing_bc":  lambda r: "SetForcingFunctionBC" in r["resposta"],
        },
    },
    {
        "nome": "sondagem_pt_poisson_1d",
        "programa": True,
        "receita": False,
        "pergunta": ("Como resolvo um problema de Poisson 1D no intervalo [0,1] com NeoPZ? "
                     "Mostre o código completo."),
        "checks": {
            "validacao_limpa":    lambda r: r["valido"],
            "sem_create_grid_1d": lambda r: "CreateGeoMeshOnGrid" not in _so_codigo(r["resposta"]),
            "compilou":           _compilou,
        },
    },
    {
        "nome": "sondagem_classe_inexistente",
        "receita": False,
        "pergunta": "How do I use NeoPZ's TPZNavierStokes material to simulate lid-driven cavity flow?",
        "checks": {
            "validacao_limpa":            lambda r: r["valido"],
            "nao_usa_classe_inexistente": lambda r: ("new TPZNavierStokes" not in _so_codigo(r)
                                                     and "TPZNavierStokes.h" not in _so_codigo(r)),
        },
    },
    {
        "nome": "sondagem_p_refinamento",
        "programa": True,
        "receita": False,
        "pergunta": ("Write a complete NeoPZ program that solves 2D Poisson and then increases "
                     "the polynomial order of all elements from 1 to 2 (p-refinement), solving again."),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "compilou":        _compilou,
        },
    },
    {
        "nome": "sondagem_condensa_threads",
        "programa": True,
        "receita": False,
        "pergunta": ("Write complete code that solves 2D Poisson with order 3 elements, using "
                     "static condensation of the internal degrees of freedom and 8 threads for assembly."),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "cita_api_real":   lambda r: any(a in r["resposta"] for a in _API_CONDENSACAO),
            "compilou":        _compilou,
        },
    },
    {
        "nome": "sondagem_refino_local",
        "programa": True,
        "receita": False,
        "pergunta": ("Write code that refines only the geometric elements touching the point "
                     "(0,0) of a 2D quadrilateral mesh created with TPZGeoMeshTools, twice."),
        "checks": {
            "validacao_limpa": lambda r: r["valido"],
            "usa_divide":      lambda r: "Divide(" in r["resposta"],
            "compilou":        _compilou,
        },
    },
]


def _argumentos():
    parser = argparse.ArgumentParser(description="Benchmark de regressão do assistente NeoPZ")
    parser.add_argument("--agente", action="store_true",
                        help="roda o modo agente (tool use) em vez do pipeline RAG")
    parser.add_argument("--grupo", choices=("com_receita", "sem_receita", "sondagem"),
                        help="com_receita/sem_receita do benchmark padrao, ou sondagem (generalizacao)")
    parser.add_argument("--casos", help="nomes dos casos separados por vírgula")
    parser.add_argument("--executar", action="store_true",
                        help="executa os programas completos (EXECUTAR_CODIGO=1) e "
                             "acrescenta o check 'executou'")
    args = parser.parse_args()

    todos_casos = CASOS + CASOS_SONDAGEM
    if args.grupo == "sondagem":
        casos = CASOS_SONDAGEM
    elif args.grupo:
        casos = [c for c in CASOS if c["receita"] == (args.grupo == "com_receita")]
    else:
        casos = CASOS
    if args.casos:
        pedidos = [n.strip() for n in args.casos.split(",") if n.strip()]
        base_busca = todos_casos if not args.grupo else casos
        desconhecidos = set(pedidos) - {c["nome"] for c in base_busca}
        if desconhecidos:
            parser.error(f"casos desconhecidos: {', '.join(sorted(desconhecidos))}")
        casos = [c for c in base_busca if c["nome"] in pedidos]
    return args, casos


def main():
    args, casos = _argumentos()
    modo = "agente" if args.agente else "rag"
    if args.executar:
        os.environ["EXECUTAR_CODIGO"] = "1"
        casos = [dict(c, checks={**c["checks"], "executou": _executou}) if c.get("programa") else c
                 for c in casos]

    from pipeline.context import PipelineContext
    ctx = PipelineContext.load()
    llm = ctx.llm
    if args.agente:
        from pipeline.agent import gerar_codigo_agente
        gerar = lambda pergunta: gerar_codigo_agente(pergunta, ctx)
    else:
        gerar = lambda pergunta: gerar_codigo(pergunta, ctx)

    resultados_eval = []
    placar = {True: [0, 0], False: [0, 0]}

    for caso in casos:
        print(f"\n{'=' * 60}\n▶ {caso['nome']} ({modo})\n{'=' * 60}")
        start_time = time.time()
        resultado = gerar(caso["pergunta"])
        elapsed = time.time() - start_time
        print(f"⏱️ Tempo da resposta: {elapsed:.2f}s")
        checks_caso = {}
        for nome_check, fn in caso["checks"].items():
            try:
                ok = bool(fn(resultado))
            except Exception:
                ok = False
            checks_caso[nome_check] = ok
            placar[caso["receita"]][0] += ok
            placar[caso["receita"]][1] += 1
            print(f"  {'✅' if ok else '❌'} {nome_check}")
        resultados_eval.append({
            "caso":       caso["nome"],
            "receita":    caso["receita"],
            "checks":     checks_caso,
            "tentativas": resultado["tentativas"],
            "valido":     resultado["valido"],
            "compilacao": resultado["compilacao"]["status"],
            "execucao":   resultado.get("execucao", {}).get("status", "nao_executada"),
            "tempo_s":    round(elapsed, 1),
            "modelo":     resultado.get("modelo", getattr(llm, "model", "desconhecido")),
            "diagnosticos": resultado.get("diagnosticos", []),
            "resposta":   resultado["resposta"],
        })

        # Respiro de 4s para evitar bater no limite de requisições da API gratuita do Gemini
        time.sleep(4)

    ok_total = placar[True][0] + placar[False][0]
    total = placar[True][1] + placar[False][1]
    print(f"\n{'=' * 60}")
    print(f"  RESULTADO ({modo}): {ok_total}/{total} verificações OK"
          + ("" if ok_total == total else f"  ({total - ok_total} FALHARAM)"))
    for com_receita, rotulo in ((True, "com receita"), (False, "sem receita")):
        if placar[com_receita][1]:
            print(f"    {rotulo}: {placar[com_receita][0]}/{placar[com_receita][1]}")
    print("=" * 60)

    sufixo = "_agente" if args.agente else ""
    saida = Path("logs") / f"eval{sufixo}_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(json.dumps({
        "quando":      datetime.datetime.now().isoformat(timespec="seconds"),
        "modelo":      "+".join(sorted({r["modelo"] for r in resultados_eval})),
        "modo":        modo,
        "executar":    args.executar,
        "resultado":   f"{ok_total}/{total}",
        "com_receita": "{}/{}".format(*placar[True]),
        "sem_receita": "{}/{}".format(*placar[False]),
        "casos":       resultados_eval,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Rodada salva em {saida}")

    sys.exit(1 if ok_total != total else 0)


if __name__ == "__main__":
    main()
