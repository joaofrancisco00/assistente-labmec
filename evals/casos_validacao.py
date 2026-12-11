"""
Conjunto de VALIDAÇÃO: perguntas que o assistente nunca viu durante o ajuste.

As rodadas 1-4 do eval_integracoes usaram sempre as mesmas 33 perguntas, e
cada receita, card, regra semântica e entrada do mapa de intenção foi feita
olhando para elas. Este conjunto mede se as melhorias generalizam.

Regras para não estragar o conjunto:
- Não criar receita, card, regra ou entrada de MAPA_INTENCAO_CLASSE a partir
  de UMA resposta ruim daqui. Corrija só o que for um problema geral (que
  apareceria em outras perguntas) e anote no relatório da rodada.
- Os checks são poucos e conservadores (fatos conferidos no fonte do NeoPZ);
  a nota que vale é a da rubrica (evals/curadoria/rubrica.md).
- Algumas perguntas estão em português, sem acentos ou com erro de digitação,
  e outras colam erro de compilação ou código: é assim que o laboratório
  pergunta.

Uso:  uv run evals/eval_integracoes.py --conjunto validacao [--tipo teoria] [--executar]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from checks_eval import (  # noqa: E402
    _compilou, _nao_tem, _prosa_tem, _sem_avisos_semanticos, _tem,
)

CASOS_VALIDACAO = [
    # ── Teoria ────────────────────────────────────────────────────────────
    {
        "nome": "v_bignumber",
        "tipo": "teoria",
        "receita": None,
        "programa": False,
        "pergunta": ("What penalty value does TPZMatPoisson use to impose Dirichlet conditions, "
                     "and how can I change it?"),
        "checks": {
            "penalidade":     _prosa_tem(r"penalt|big\s*number|fBigNumber"),
            "setbignumber":   _prosa_tem(r"SetBigNumber"),
        },
    },
    {
        "nome": "v_tipos_bc",
        "tipo": "teoria",
        "receita": None,
        "programa": False,
        "pergunta": ("quais sao os tipos de condicao de contorno do TPZMatPoisson (o numero do type "
                     "no CreateBC) e o que o val1 e o val2 significam em cada um?"),
        "checks": {
            "dirichlet_0":    _prosa_tem(r"\b0\b[^\n]{0,60}Dirichlet|Dirichlet[^\n]{0,60}\b0\b"),
            "neumann_1":      _prosa_tem(r"\b1\b[^\n]{0,60}Neumann|Neumann[^\n]{0,60}\b1\b"),
            "val2":           _prosa_tem(r"val2"),
        },
    },
    {
        "nome": "v_variaveis_darcy_misto",
        "tipo": "teoria",
        "receita": None,
        "programa": False,
        "pergunta": ("Which variable names can I pass to TPZVTKGenerator to plot the flux and the "
                     "pressure of a TPZMixedDarcyFlow problem?"),
        "checks": {
            "flux":           _prosa_tem(r'"Flux"'),
            "pressure":       _prosa_tem(r'"Pressure"'),
        },
    },
    {
        "nome": "v_solucao_no_ponto",
        "tipo": "teoria",
        "receita": None,
        "programa": False,
        "pergunta": ("como eu pego o valor da solucao num ponto (x,y) qualquer da malha depois de "
                     "resolver? tenho as coordenadas fisicas, nao sei em qual elemento o ponto ta"),
        "checks": {
            "findelement":    _prosa_tem(r"FindElement"),
            "solution_qsi":   _prosa_tem(r"Solution\s*\(\s*\w*qsi"),
        },
    },
    {
        "nome": "v_programa_lento",
        "tipo": "teoria",
        "receita": None,
        "programa": False,
        "pergunta": ("My NeoPZ program is about 10 times slower than my colleague's with the same "
                     "mesh and the same code. What should I check first?"),
        "checks": {
            "release":        _prosa_tem(r"Release|CMAKE_BUILD_TYPE"),
            "pzdebug":        _prosa_tem(r"PZDEBUG|Debug\s+build|debug\s+mode"),
        },
    },
    {
        "nome": "v_solucao_zero",
        "tipo": "teoria",
        "receita": None,
        "programa": False,
        "pergunta": ("I solved a Poisson problem with TPZMatPoisson and the solution is zero "
                     "everywhere. The mesh has 400 elements and NEquations() is 441. What are the "
                     "usual causes?"),
        "checks": {
            "fonte":          _prosa_tem(r"SetForcingFunction|forcing|source"),
            "material_id":    _prosa_tem(r"material\s*id|matid|InsertMaterialObject"),
        },
    },
    {
        "nome": "v_erro_include_poisson",
        "tipo": "teoria",
        "receita": None,
        "programa": False,
        "pergunta": ("I get this compiler error:\n\n"
                     "error: 'TPZMatPoisson' was not declared in this scope; did you mean 'TPZMaterial'?\n"
                     "   auto *mat = new TPZMatPoisson<STATE>(1, 2);\n\n"
                     "What is missing?"),
        "checks": {
            "header":         _prosa_tem(r"TPZMatPoisson\.h"),
            "sem_neopz_h":    _nao_tem(r'#\s*include\s*[<"]NeoPZ\.h'),
        },
    },
    {
        "nome": "v_erro_createbc_val2",
        "tipo": "teoria",
        "receita": None,
        "programa": False,
        "pergunta": ("This does not compile:\n\n```cpp\nTPZFMatrix<STATE> val1(1, 1, 0.), val2(1, 1, 0.);\n"
                     "auto *bc = mat->CreateBC(mat, -1, 0, val1, val2);\n```\n\n"
                     "error: no matching function for call to 'CreateBC'. Why?"),
        "checks": {
            "val2_vetor":     _prosa_tem(r"TPZVec|TPZManVector"),
        },
    },
    {
        "nome": "v_hcurl",
        "tipo": "teoria",
        "receita": None,
        "programa": False,
        "pergunta": ("Which create functions must I call on the TPZCompMesh to get an H(curl) "
                     "approximation space, and which NeoPZ materials use H(curl)?"),
        "checks": {
            "create_hcurl":   _prosa_tem(r"SetAllCreateFunctionsHCurl"),
            "materiais":      _prosa_tem(r"Wgma|Electromagnetics|TPZPlanarWg|TPZScattering|waveguide"),
        },
    },
    {
        "nome": "v_condensacao",
        "tipo": "teoria",
        "receita": None,
        "programa": False,
        "pergunta": ("What is static condensation in NeoPZ and how do I turn it on for a mixed "
                     "problem built with TPZHDivApproxCreator?"),
        "checks": {
            "setshouldcondense": _prosa_tem(r"SetShouldCondense"),
            "conceito":       _prosa_tem(r"internal|interior|TPZCondensedCompEl"),
        },
    },
    {
        "nome": "v_nao_simetrico",
        "tipo": "teoria",
        "receita": None,
        "programa": False,
        "pergunta": ("pra um problema de conveccao-difusao (matriz nao simetrica) qual matriz "
                     "estrutural e qual solver direto eu uso no neopz?"),
        "checks": {
            "elu":            _prosa_tem(r"\bELU\b"),
            "estrutura_nsym": _prosa_tem(r"TPZSkylineNSymStructMatrix|TPZFStructMatrix|TPZSpStructMatrix"),
        },
    },
    {
        "nome": "v_elasticidade3d_bc",
        "tipo": "teoria",
        "receita": None,
        "programa": False,
        "pergunta": ("For TPZElasticity3D, what sizes must val1 and val2 have in CreateBC for a "
                     "Dirichlet condition on the displacement?"),
        "checks": {
            "val1_3x3":       _prosa_tem(r"val1[^\n]{0,80}3\s*(?:[x×,]|by)\s*3|3\s*[x×]\s*3"),
            "val2_3":         _prosa_tem(r"val2[^\n]{0,80}\b3\b|three"),
        },
    },
    {
        "nome": "v_ordem_integracao",
        "tipo": "teoria",
        "receita": None,
        "programa": False,
        "pergunta": ("How does NeoPZ choose the integration order in an element, and how do I "
                     "increase it when my forcing function is not a polynomial?"),
        "checks": {
            "forcing_order":  _prosa_tem(r"SetForcingFunction"),
            "regra":          _prosa_tem(r"2\s*\*?\s*p|twice|IntegrationRuleOrder"),
        },
    },
    {
        "nome": "v_hp",
        "tipo": "teoria",
        "receita": None,
        "programa": False,
        "pergunta": "Can I use different polynomial orders in different elements of the same H1 mesh? How?",
        "checks": {
            "prefine":        _prosa_tem(r"PRefine"),
        },
    },
    {
        "nome": "v_neumann_puro",
        "tipo": "teoria",
        "receita": None,
        "programa": False,
        "pergunta": ("meu Poisson so com condicao de Neumann em todo o contorno da erro no ECholesky "
                     "(matriz nao positiva definida). oque ta errado?"),
        "checks": {
            "singular":       _prosa_tem(r"singular|null\s*space|kernel|constant|defined\s+up\s+to"),
            "remedio":        _prosa_tem(r"fix|pin|Dirichlet|Lagrange|one\s+point"),
        },
    },
    {
        "nome": "v_vtk_passos",
        "tipo": "teoria",
        "receita": None,
        "programa": False,
        "pergunta": ("In a transient simulation I want one .vtk file per time step with "
                     "TPZVTKGenerator. How do I do it?"),
        "checks": {
            "setstep":        _prosa_tem(r"SetStep"),
            "do":             _prosa_tem(r"\.Do\s*\("),
        },
    },
    # ── Código ────────────────────────────────────────────────────────────
    {
        "nome": "v_malha_1d",
        "receita": None,
        "programa": True,
        "pergunta": ("Write a complete NeoPZ program that solves -u'' = 1 on [0,1] with "
                     "u(0) = u(1) = 0 on a 1D mesh with 10 elements and compares the computed "
                     "value at x = 0.5 with the exact value 0.125."),
        "checks": {
            "malha_1d":       _tem(r"CreateGeoMesh1D|EOned|TPZGeoLinear"),
            "poisson":        _tem(r"\bTPZMatPoisson\b"),
            "regras_semanticas": _sem_avisos_semanticos,
            "compilou":       _compilou,
        },
    },
    {
        "nome": "v_elasticidade_3d",
        "receita": None,
        "programa": True,
        "pergunta": ("Write a complete NeoPZ program for 3D linear elasticity on the unit cube with "
                     "hexahedral elements: the face x = 0 is clamped, the body is loaded by its own "
                     "weight, and the displacement is written to VTK."),
        "checks": {
            "elasticidade3d": _tem(r"\bTPZElasticity3D\b"),
            "hexaedro":       _tem(r"EHexahedral|ECube"),
            "regras_semanticas": _sem_avisos_semanticos,
            "compilou":       _compilou,
        },
    },
    {
        "nome": "v_placa_tracao",
        "receita": None,
        "programa": True,
        "pergunta": ("Write a complete NeoPZ program for a 2D plane stress plate [0,2]x[0,1] clamped "
                     "on the left side and pulled with a uniform traction on the right side, using "
                     "TPZElasticity2D, and print the maximum horizontal displacement."),
        "checks": {
            "elasticidade2d": _tem(r"\bTPZElasticity2D\b"),
            "neumann":        _tem(r"CreateBC\s*\([^;]*,\s*1\s*,"),
            "regras_semanticas": _sem_avisos_semanticos,
            "compilou":       _compilou,
        },
    },
    {
        "nome": "v_cg_jacobi",
        "receita": None,
        "programa": False,
        "pergunta": ("Show a snippet that solves the system of a TPZLinearAnalysis with conjugate "
                     "gradient preconditioned by Jacobi instead of a direct solver."),
        "checks": {
            "cg":             _tem(r"\bSetCG\s*\("),
            "jacobi":         _tem(r"\bSetJacobi\s*\("),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    {
        "nome": "v_funcao_solucao_ponto",
        "receita": None,
        "programa": False,
        "pergunta": ("Write a C++ function that receives a TPZCompMesh* with a solved H1 problem and "
                     "a physical point x, and returns the value of the \"Solution\" variable at x."),
        "checks": {
            "findelement":    _tem(r"\bFindElement\s*\("),
            "solution":       _tem(r"->\s*Solution\s*\("),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    {
        "nome": "v_ordem_por_elemento",
        "receita": None,
        "programa": False,
        "pergunta": ("Show how to raise the polynomial order to 3 only in the computational elements "
                     "whose center has x > 0.5, in an H1 mesh that was built with order 1."),
        "checks": {
            "prefine":        _tem(r"\bPRefine\s*\("),
            "expandsolution_ou_renumera": _tem(r"ExpandSolution|AdjustBoundaryElements|"
                                              r"InitializeBlock|NEquations"),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    {
        "nome": "v_darcy_misto_condensado",
        "receita": None,
        "programa": True,
        "pergunta": ("Write a complete NeoPZ program for mixed Darcy flow on the unit square using "
                     "TPZHDivApproxCreator and TPZMixedDarcyFlow, with static condensation turned "
                     "on, and write the flux and the pressure to VTK."),
        "checks": {
            "approx_creator": _tem(r"\bTPZHDivApproxCreator\b"),
            "darcy_misto":    _tem(r"\bTPZMixedDarcyFlow\b"),
            "condensa":       _tem(r"SetShouldCondense\s*\(\s*true"),
            "sem_cholesky":   _nao_tem(r"\bECholesky\b"),
            "regras_semanticas": _sem_avisos_semanticos,
            "compilou":       _compilou,
        },
    },
    {
        "nome": "v_conveccao_difusao",
        "receita": None,
        "programa": True,
        "pergunta": ("escreve um programa completo do neopz pra conveccao-difusao estacionaria 2D "
                     "-k lap(u) + b.grad(u) = 1 no quadrado unitario, u = 0 na borda, com k = 0.01 "
                     "e b = (1,0). preciso escrever meu proprio material?"),
        "checks": {
            "material_proprio": _tem(r"\bTPZMatBase\s*<|\bContribute\s*\("),
            "solver_nsym":    _tem(r"\bELU\b"),
            "regras_semanticas": _sem_avisos_semanticos,
            "compilou":       _compilou,
        },
    },
    {
        "nome": "v_corrigir_bc_esquecida",
        "receita": None,
        "programa": False,
        "pergunta": ("The solution of this code is zero everywhere. Fix it.\n\n```cpp\n"
                     "auto *mat = new TPZMatPoisson<STATE>(1, 2);\n"
                     "mat->SetForcingFunction([](const TPZVec<REAL> &x, TPZVec<STATE> &f){ f[0] = 1.; }, 0);\n"
                     "cmesh->InsertMaterialObject(mat);\n"
                     "TPZFMatrix<STATE> val1(1, 1, 0.);\nTPZManVector<STATE, 1> val2 = {0.};\n"
                     "auto *bc = mat->CreateBC(mat, 2, 0, val1, val2);\n"
                     "cmesh->AutoBuild();\n```\n\nThe boundary elements of the geometric mesh have material id 2."),
        "checks": {
            "insere_bc":      _tem(r"InsertMaterialObject\s*\(\s*bc\s*\)"),
            "antes_autobuild": _tem(r"InsertMaterialObject\s*\(\s*bc\s*\)[\s\S]*AutoBuild"),
        },
    },
    {
        "nome": "v_erro_l2_lambda",
        "receita": None,
        "programa": False,
        "pergunta": ("Show a snippet that computes the L2 error of a TPZMatPoisson solution against "
                     "the exact solution u = sin(pi x) sin(pi y), written as a lambda (no "
                     "TLaplaceExample1)."),
        "checks": {
            "setexact":       _tem(r"\bSetExact(?:Sol)?\s*\("),
            "postprocesserror": _tem(r"\bPostProcessError\s*\("),
            "derivada":       _tem(r"TPZFMatrix\s*<\s*STATE\s*>\s*&"),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    {
        "nome": "v_vtk_por_passo",
        "receita": None,
        "programa": False,
        "pergunta": ("Show the time loop part of a transient NeoPZ code that writes one VTK file "
                     "per time step with TPZVTKGenerator."),
        "checks": {
            "setstep":        _tem(r"\bSetStep\s*\("),
            "do":             _tem(r"\.Do\s*\("),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    {
        "nome": "v_dominio_l",
        "receita": None,
        "programa": True,
        "pergunta": ("programa completo: Poisson no dominio em L [0,2]x[0,2] menos [1,2]x[1,2], com "
                     "malha de 3 quadrilaterais criada a mao (nos e elementos), refinada "
                     "uniformemente 3 vezes, u = 0 no contorno e f = 1."),
        "checks": {
            "malha_a_mao":    _tem(r"NodeVec|CreateGeoElement|TPZGeoElRefPattern"),
            "conectividade":  _tem(r"BuildConnectivity\s*\("),
            "refina":         _tem(r"Divide\s*\(|UniformRefine"),
            "regras_semanticas": _sem_avisos_semanticos,
            "compilou":       _compilou,
        },
    },
    {
        "nome": "v_bignumber_codigo",
        "receita": None,
        "programa": False,
        "pergunta": ("Show how to lower the Dirichlet penalty of a TPZMatPoisson boundary condition "
                     "to 1e8 because my matrix is badly conditioned."),
        "checks": {
            "setbignumber":   _tem(r"\bSetBigNumber\s*\("),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
]
