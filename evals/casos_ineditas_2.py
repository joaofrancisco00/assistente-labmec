"""
Conjunto INEDITAS 2: 30 perguntas novas, escritas em 2026-12-14 antes da
etapa de melhorias C, para substituir a reserva (que ja guiou ajustes e
deixou de ser inedita).

Regras, as mesmas da reserva:
- nao consertar nada mirando uma pergunta daqui;
- a nota que vale e a da rubrica; os checks so pegam o grosseiro;
- rodar com moderacao: a primeira rodada e a linha de base da etapa C, e a
  ultima e a checagem final.

Mistura teoria, trechos curtos, programas completos e armadilhas (classes que
nao existem), em ingles e em portugues, em temas que os outros conjuntos quase
nao tocam:
- elasticidade 3D;
- H(div) em 3D;
- condicao de Robin;
- Dirichlet variavel;
- taxa de convergencia;
- refinamento uniforme;
- malha 1D;
- TPZGeoElBC;
- VTK da malha geometrica;
- fluxo na fronteira;
- solucao complexa;
- analise transiente.

Uso:  uv run evals/eval_integracoes.py --conjunto ineditas2 --executar
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from checks_eval import (  # noqa: E402
    _codigo_nao_tem, _compilou, _nao_tem, _prosa_tem, _sem_avisos_semanticos, _tem,
)

_NEGA = (r"do(?:es)? not (?:exist|have|provide|ship|support|include)|do(?:es)?n't (?:exist|have|provide|support)|"
         r"no such class|there is no|not part of|is not available|não existe|n[aã]o (?:h[aá]|tem|possui|l[eê])|"
         r"nenhuma classe|not (?:a|an) (?:NeoPZ|existing)")

CASOS_INEDITAS_2 = [
    # ── Teoria ──────────────────────────────────────────────────────────────
    {
        "nome": "n_connect_vs_node",
        "tipo": "teoria", "receita": None, "programa": False,
        "pergunta": "What is the difference between a TPZConnect and a TPZGeoNode in NeoPZ?",
        "checks": {
            "connect_dof": _prosa_tem(r"degrees? of freedom|dofs?|equations?|shape functions?"),
            "geonode":     _prosa_tem(r"coordinat"),
        },
    },
    {
        "nome": "n_setdimmodel",
        "tipo": "teoria", "receita": None, "programa": False,
        "pergunta": "pra que serve o cmesh->SetDimModel(dim)? o que acontece se eu esquecer?",
        "checks": {
            "dimensao": _prosa_tem(r"dimens"),
            "autobuild": _prosa_tem(r"AutoBuild|elementos? (?:de|do) dom[ií]nio|domain elements?"),
        },
    },
    {
        "nome": "n_bignumber",
        "tipo": "teoria", "receita": None, "programa": False,
        "pergunta": ("How does TPZMatPoisson impose a Dirichlet condition (type 0) internally, and "
                     "why can it make the matrix badly conditioned?"),
        "checks": {
            "penalidade": _prosa_tem(r"penalt|BigNumber|big number|1e\s*1[0-9]|10\^1[0-9]"),
        },
    },
    {
        "nome": "n_hdiv_vs_h1_conservacao",
        "tipo": "teoria", "receita": None, "programa": False,
        "pergunta": ("por que a formulacao mista H(div) x L2 conserva massa localmente e a H1 nao? "
                     "quando vale a pena usar a mista no NeoPZ?"),
        "checks": {
            "fluxo_normal": _prosa_tem(r"normal"),
            "local":        _prosa_tem(r"local|por elemento|each element|element-?wise|cada elemento"),
        },
    },
    {
        "nome": "n_taxa_convergencia",
        "tipo": "teoria", "receita": None, "programa": False,
        "pergunta": ("With continuous H1 elements of order p and a smooth solution, what convergence "
                     "rates should I expect for the L2 and H1 errors as I halve h, and how do I "
                     "compute the rate from two runs?"),
        "checks": {
            "p_mais_1": _prosa_tem(r"p\s*\+\s*1|k\s*\+\s*1"),
            "log":      _prosa_tem(r"\blog"),
        },
    },
    # ── Armadilhas ──────────────────────────────────────────────────────────
    {
        "nome": "n_trap_matheat",
        "tipo": "teoria", "receita": None, "programa": False,
        "pergunta": "How do I use TPZMatHeat to solve steady heat conduction with conductivity k = 5?",
        "checks": {
            "nega":    _prosa_tem(_NEGA),
            "poisson": _prosa_tem(r"TPZMatPoisson|TPZDarcyFlow"),
        },
    },
    {
        "nome": "n_trap_stokes",
        "tipo": "teoria", "receita": None, "programa": False,
        "pergunta": "Qual o construtor do TPZStokesMaterial para resolver Stokes 2D?",
        "checks": {
            "nega": _prosa_tem(_NEGA),
        },
    },
    {
        "nome": "n_trap_smoother",
        "tipo": "teoria", "receita": None, "programa": False,
        "pergunta": "Can I improve the quality of my triangle mesh with TPZMeshSmoother::Smooth(gmesh)?",
        "checks": {
            "nega":     _prosa_tem(_NEGA),
            "sem_uso":  _codigo_nao_tem(r"TPZMeshSmoother\s*::\s*Smooth\s*\("),
        },
    },
    # ── Trechos curtos ──────────────────────────────────────────────────────
    {
        "nome": "n_refino_uniforme",
        "tipo": "codigo", "receita": None, "programa": False,
        "pergunta": ("Snippet: refine every element of my 2D geometric mesh uniformly twice "
                     "(boundary elements too) before building the computational mesh."),
        "checks": {
            "divide": _tem(r"\bDivide\s*\(|UniformRefinement|TPZRefPatternTools|TPZCheckGeom"),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    {
        "nome": "n_geoelbc_lado",
        "tipo": "codigo", "receita": None, "programa": False,
        "pergunta": ("Snippet: my gmesh has only domain elements. Create boundary elements with "
                     "material id -1 on every edge that has no neighbour."),
        "checks": {
            "geoelbc":  _tem(r"\bTPZGeoElBC\b|CreateBCGeoEl"),
            "vizinho":  _tem(r"Neighbour|NNeighbours"),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    {
        "nome": "n_vtk_geomesh",
        "tipo": "codigo", "receita": None, "programa": False,
        "pergunta": "como eu exporto so a malha geometrica para o Paraview, para ver os ids de material?",
        "checks": {
            "vtkgeomesh": _tem(r"\bTPZVTKGeoMesh\b"),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    {
        "nome": "n_robin",
        "tipo": "codigo", "receita": None, "programa": False,
        "pergunta": ("Snippet: a Robin condition du/dn + 2u = 3 on the boundary id EBCRight for "
                     "TPZMatPoisson. Which type and which val1/val2?"),
        "checks": {
            "tipo2":  _tem(r"CreateBC\s*\([^;]*,\s*2\s*,"),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    {
        "nome": "n_dirichlet_funcao",
        "tipo": "codigo", "receita": None, "programa": False,
        "pergunta": ("Snippet: impose u = x^2 - y on the whole boundary of a Poisson problem "
                     "(not a constant value)."),
        "checks": {
            "forcing_bc": _tem(r"SetForcingFunctionBC"),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    {
        "nome": "n_erro_por_elemento",
        "tipo": "codigo", "receita": None, "programa": False,
        "pergunta": ("I already call an.PostProcessError(errors, false). How do I also get the "
                     "error of each element, to see where it is largest?"),
        "checks": {
            "store": _tem(r"PostProcessError\s*\([^)]*true|ElementSolution|EvaluateError"),
        },
    },
    {
        "nome": "n_fluxo_fronteira",
        "tipo": "codigo", "receita": None, "programa": False,
        "pergunta": ("depois de resolver o Darcy misto, como calculo a vazao total que sai pela "
                     "fronteira da direita?"),
        "checks": {
            "integra": _tem(r"Integrate|IntegrateSolution|Flux|Normal"),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    {
        "nome": "n_numero_equacoes_condensado",
        "tipo": "codigo", "receita": None, "programa": False,
        "pergunta": ("Snippet: print how many equations my mesh has before and after static "
                     "condensation."),
        "checks": {
            "nequations": _tem(r"NEquations\s*\("),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    {
        "nome": "n_complexo",
        "tipo": "teoria", "receita": None, "programa": False,
        "pergunta": ("Can NeoPZ solve a problem with complex unknowns (e.g. Helmholtz)? Which "
                     "scalar type and which template arguments do I use?"),
        "checks": {
            "cstate": _prosa_tem(r"CSTATE|std::complex"),
        },
    },
    {
        "nome": "n_transiente",
        "tipo": "teoria", "receita": None, "programa": False,
        "pergunta": ("Quero resolver u_t - Δu = 0 com Euler implicito no NeoPZ. Tem uma classe "
                     "pronta para isso ou eu monto o passo de tempo na mao?"),
        "checks": {
            "passo": _prosa_tem(r"\bdt\b|delta\s*t|passo de tempo|time step"),
        },
    },
    {
        "nome": "n_solucao_nos_nos",
        "tipo": "codigo", "receita": None, "programa": False,
        "pergunta": ("Snippet: print the value of the Poisson solution at every vertex of the "
                     "geometric mesh after solving."),
        "checks": {
            "solution": _tem(r"\bSolution\s*\("),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    {
        "nome": "n_print_malha",
        "tipo": "codigo", "receita": None, "programa": False,
        "pergunta": "como eu imprimo a malha computacional num arquivo texto para depurar?",
        "checks": {
            "print": _tem(r"->\s*Print\s*\(|\.Print\s*\("),
        },
    },
    # ── Programas completos ─────────────────────────────────────────────────
    {
        "nome": "n_elasticidade_3d_cubo",
        "tipo": "codigo", "receita": None, "programa": True,
        "pergunta": ("Write a complete NeoPZ program: unit cube of hexahedra, linear elasticity "
                     "with E = 1000 and nu = 0.25, face z = 0 clamped, uniform pressure 1 pushing "
                     "down on the face z = 1. Print the average vertical displacement of the top "
                     "face."),
        "checks": {
            "elasticidade3d":    _tem(r"\bTPZElasticity3D\b"),
            "regras_semanticas": _sem_avisos_semanticos,
            "compilou":          _compilou,
        },
    },
    {
        "nome": "n_poisson_1d",
        "tipo": "codigo", "receita": None, "programa": True,
        "pergunta": ("Programa NeoPZ completo: -u'' = 1 em (0,1), u(0) = u(1) = 0, 16 elementos "
                     "lineares. Imprima u(0.5) e compare com 1/8."),
        "checks": {
            "poisson":           _tem(r"\bTPZMatPoisson\b"),
            "regras_semanticas": _sem_avisos_semanticos,
            "compilou":          _compilou,
        },
    },
    {
        "nome": "n_convergencia_programa",
        "tipo": "codigo", "receita": None, "programa": True,
        "pergunta": ("Write a complete NeoPZ program that solves -Δu = f on the unit square with "
                     "exact solution u = sin(pi x) sin(pi y), p = 2, on 4x4, 8x8 and 16x16 "
                     "quadrilateral meshes, and prints the L2 error and the observed rate."),
        "checks": {
            "postprocesserror":  _tem(r"PostProcessError"),
            "regras_semanticas": _sem_avisos_semanticos,
            "compilou":          _compilou,
        },
    },
    {
        "nome": "n_darcy_3d_misto",
        "tipo": "codigo", "receita": None, "programa": True,
        "pergunta": ("Write a complete NeoPZ program for mixed Darcy flow in the unit cube with "
                     "tetrahedra: pressure 1 on x = 0, pressure 0 on x = 1, no flow elsewhere. "
                     "Print the number of equations."),
        "checks": {
            "misto":             _tem(r"TPZMixedDarcyFlow|TPZHDivApproxCreator"),
            "regras_semanticas": _sem_avisos_semanticos,
            "compilou":          _compilou,
        },
    },
    {
        "nome": "n_robin_programa",
        "tipo": "codigo", "receita": None, "programa": True,
        "pergunta": ("Programa completo: Laplace no quadrado unitario, u = 0 na esquerda, "
                     "condicao de Robin du/dn + u = 1 na direita, topo e base isolados. Imprima a "
                     "solucao no ponto (1, 0.5)."),
        "checks": {
            "regras_semanticas": _sem_avisos_semanticos,
            "compilou":          _compilou,
        },
    },
    {
        "nome": "n_placa_furo_gmsh",
        "tipo": "codigo", "receita": None, "programa": True,
        "pergunta": ("Write a complete NeoPZ program that reads plate.msh (Gmsh, physical groups "
                     "'Domain', 'Left', 'Right', 'Hole') and solves 2D plane-stress elasticity "
                     "with the left edge clamped and a traction of 1 in x on the right edge."),
        "checks": {
            "gmshreader":        _tem(r"\bTPZGmshReader\b"),
            "elasticidade":      _tem(r"\bTPZElasticity2D\b"),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    {
        "nome": "n_p_adaptativo",
        "tipo": "codigo", "receita": None, "programa": True,
        "pergunta": ("Write a complete NeoPZ Poisson program on the L-shaped domain or the unit "
                     "square (your choice) that starts with p = 1 everywhere and raises to p = 3 the "
                     "elements touching the corner (0,0), then solves and writes VTK."),
        "checks": {
            "prefine":           _tem(r"PRefine"),
            "regras_semanticas": _sem_avisos_semanticos,
            "compilou":          _compilou,
        },
    },
    {
        "nome": "n_h1_creator_condensado",
        "tipo": "codigo", "receita": None, "programa": True,
        "pergunta": ("Write a complete NeoPZ program that solves a 2D Poisson problem with "
                     "TPZH1ApproxCreator, p = 4, with static condensation of the internal "
                     "unknowns, and prints the number of equations."),
        "checks": {
            "h1creator":         _tem(r"\bTPZH1ApproxCreator\b"),
            "regras_semanticas": _sem_avisos_semanticos,
            "compilou":          _compilou,
        },
    },
    {
        "nome": "n_calor_fonte",
        "tipo": "codigo", "receita": None, "programa": True,
        "pergunta": ("faz um programa que calcula a temperatura numa barra quadrada de lado 1 com "
                     "uma fonte de calor q = 10 dentro e as bordas a 20 graus"),
        "checks": {
            "poisson":           _tem(r"\bTPZMatPoisson\b"),
            "sem_condutividade": _nao_tem(r"SetConductivity|SetParameters"),
            "regras_semanticas": _sem_avisos_semanticos,
            "compilou":          _compilou,
        },
    },
    {
        "nome": "n_matriz_esparsa_info",
        "tipo": "codigo", "receita": None, "programa": True,
        "pergunta": ("Write a complete NeoPZ program that assembles a 2D Poisson problem on a 10x10 "
                     "triangle mesh with p = 2 and prints the number of equations and the "
                     "bandwidth (or number of nonzeros) of the global matrix before solving."),
        "checks": {
            "regras_semanticas": _sem_avisos_semanticos,
            "compilou":          _compilou,
        },
    },
]
