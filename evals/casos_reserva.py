"""
Conjunto de RESERVA: 30 perguntas novas, ainda nunca rodadas.

Foi escrito junto com casos_validacao.py e guardado para a rodada em que o
conjunto de validação deixar de ser inédito (depois de rodá-lo algumas vezes
e consertar problemas gerais vistos nele, ele passa a orientar o ajuste
também). Valem as mesmas regras de casos_validacao.py: não consertar nada
mirando uma pergunta daqui, e a nota que vale é a da rubrica.

Cobre o que os outros dois conjuntos quase não tocam: armadilhas (classes e
leitores que não existem), erros de link e de ordem de delete, nomes de
variáveis do VTK, matriz global num arquivo, integral e medida por elemento,
projeção L2, viga com peso próprio, tetraedros em 3D.

Uso:  uv run evals/eval_integracoes.py --conjunto reserva --executar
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

CASOS_RESERVA = [
    # ── Teoria ──────────────────────────────────────────────────────────────
    {
        "nome": "r_multifisica_vs_cmesh",
        "tipo": "teoria", "receita": None, "programa": False,
        "pergunta": ("qual a diferenca entre TPZCompMesh e TPZMultiphysicsCompMesh? "
                     "quando eu preciso usar a segunda?"),
        "checks": {
            "build_multiphysics": _prosa_tem(r"BuildMultiphysicsSpace|TPZHDivApproxCreator|CreateApproximationSpace"),
            "malhas_atomicas":    _prosa_tem(r"at[oô]mic|meshvec|vector of (?:computational )?meshes|"
                                             r"v[aá]rias malhas|one mesh per|uma malha (?:para|por) cada"),
        },
    },
    {
        "nome": "r_hcurl_espaco",
        "tipo": "teoria", "receita": None, "programa": False,
        "pergunta": ("Which approximation space and create functions should I use in NeoPZ for a "
                     "time-harmonic Maxwell (curl-curl) problem, and why not plain H1 elements?"),
        "checks": {
            "hcurl":      _prosa_tem(r"SetAllCreateFunctionsHCurl|H\s*\(\s*curl\s*\)"),
            "tangencial": _prosa_tem(r"tangential|tangencial"),
        },
    },
    {
        "nome": "r_phi_dphix",
        "tipo": "teoria", "receita": None, "programa": False,
        "pergunta": ("no Contribute do meu material, o que sao data.phi, data.dphix e data.axes? "
                     "por que se usa dphix e nao dphi?"),
        "checks": {
            "axes":   _prosa_tem(r"\baxes\b"),
            "master": _prosa_tem(r"master|refer[eê]ncia|reference element|elemento mestre|\bqsi\b|\bxi\b"),
        },
    },
    {
        "nome": "r_geoel_compel",
        "tipo": "teoria", "receita": None, "programa": False,
        "pergunta": ("How do I go from a TPZCompEl to its geometric element and back? And why do "
                     "some TPZGeoEl have no computational element at all?"),
        "checks": {
            "reference": _prosa_tem(r"Reference\s*\("),
            "motivo":    _prosa_tem(r"leaf|folha|has (?:sub)?el|children|sons|filhos|refined|refinad|"
                                    r"no material|material id"),
        },
    },
    {
        "nome": "r_diretos_comparacao",
        "tipo": "teoria", "receita": None, "programa": False,
        "pergunta": "qual a diferença entre ECholesky, ELDLt e ELU no NeoPZ e quando uso cada um?",
        "checks": {
            "tres":        lambda r: all(n in r["resposta"] for n in ("ECholesky", "ELDLt", "ELU")),
            "definida":    _prosa_tem(r"positive[- ]definite|positiva[- ]definida|\bSPD\b"),
            "indefinida":  _prosa_tem(r"indefinit|indefinid|saddle|ponto de sela"),
            "nao_simetrica": _prosa_tem(r"non-?symmetric|unsymmetric|n[aã]o[- ]sim[eé]tric"),
        },
    },
    {
        "nome": "r_neumann_significado",
        "tipo": "teoria", "receita": None, "programa": False,
        "pergunta": ("In TPZMatPoisson, what exactly does the value I pass to a Neumann boundary "
                     "condition (type 1) represent, and which way does the normal point?"),
        "checks": {
            "tipo1":  _prosa_tem(r"type\s*1|tipo\s*1|Neumann"),
            "normal": _prosa_tem(r"outward|exterior|pointing out|aponta para fora|para fora"),
        },
    },
    {
        "nome": "r_ordem_integracao_forcing",
        "tipo": "teoria", "receita": None, "programa": False,
        "pergunta": ("My source term is exp(x)*sin(10*y) and the L2 error stops decreasing when I "
                     "refine. Could it be numerical integration? How do I make NeoPZ integrate the "
                     "source more accurately?"),
        "checks": {
            "ordem_no_forcing": _prosa_tem(r"SetForcingFunction\s*\([^;)]*,\s*\w+\s*\)|"
                                           r"second argument|segundo argumento|polynomial order of the"),
        },
    },
    # ── Armadilhas: classes/recursos que não existem ─────────────────────────
    {
        "nome": "r_trap_meshrefiner",
        "tipo": "teoria", "receita": None, "programa": False,
        "pergunta": ("How do I use TPZMeshRefiner to do adaptive refinement driven by the error "
                     "estimate in NeoPZ?"),
        "checks": {
            "nao_usa": _codigo_nao_tem(r"\bTPZMeshRefiner\b"),
            "nega":    _prosa_tem(_NEGA),
            "divide":  _prosa_tem(r"Divide\s*\(|gRefDBase|TPZRefPattern"),
        },
    },
    {
        "nome": "r_trap_abaqus",
        "tipo": "teoria", "receita": None, "programa": False,
        "pergunta": "o neopz le malha do abaqus (.inp)? qual classe eu uso?",
        "checks": {
            "nao_inventa": _codigo_nao_tem(r"\bTPZ\w*(?:Abaqus|Inp)\w*\b"),
            "nega":        _prosa_tem(_NEGA),
            "alternativa": _prosa_tem(r"TPZGmshReader|gmsh"),
        },
    },
    {
        "nome": "r_trap_navier",
        "tipo": "teoria", "receita": None, "programa": False,
        "pergunta": "Which NeoPZ material class should I use for incompressible Navier-Stokes?",
        "checks": {
            "nao_inventa": _codigo_nao_tem(r"\bTPZNavierStokes\w*\b"),
            "nega_ou_legado": _prosa_tem(_NEGA + r"|legacy|needrefactor|old API|API antiga"),
        },
    },
    # ── Depuração: código ou erro colado ──────────────────────────────────────
    {
        "nome": "r_bc_sem_material",
        "tipo": "teoria", "receita": None, "programa": False,
        "pergunta": ("criei a malha com CreateGeoMeshOnGrid passando matids {1,2,2,2,2} e so inseri "
                     "o TPZMatPoisson com id 1. o solver reclama que a matriz é singular / a solução "
                     "sai nan. oq ta errado?"),
        "checks": {
            "createbc":  _prosa_tem(r"CreateBC"),
            "id_2":      _prosa_tem(r"(?:id|matid|material)\s*(?:=\s*)?2\b|\b2\b[^\n]{0,40}(?:boundary|contorno)"),
        },
    },
    {
        "nome": "r_createbc_val2",
        "tipo": "codigo", "receita": None, "programa": False,
        "pergunta": ("This does not compile:\n\n"
                     "TPZFMatrix<STATE> val1(1,1,0.), val2(1,1,1.);\n"
                     "auto *bc = mat->CreateBC(mat, 2, 0, val1, val2);\n\n"
                     "error: no matching function for call to 'TPZMatPoisson<double>::CreateBC("
                     "TPZMatPoisson<double>*&, int, int, TPZFMatrix<double>&, TPZFMatrix<double>&)'\n"
                     "How do I fix it?"),
        "checks": {
            "val2_vetor":        _tem(r"(?:TPZManVector|TPZVec)\s*<\s*STATE[^>]*>\s*val2"),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    {
        "nome": "r_default_porder",
        "tipo": "codigo", "receita": None, "programa": False,
        "pergunta": ("error: 'class TPZCompMesh' has no member named 'SetDefaultPOrder'. "
                     "como eu seto a ordem polinomial então?"),
        "checks": {
            "set_default_order": _prosa_tem(r"SetDefaultOrder\s*\("),
            "antes_autobuild":   _prosa_tem(r"AutoBuild"),
        },
    },
    {
        "nome": "r_vtk_campo_errado",
        "tipo": "teoria", "receita": None, "programa": False,
        "pergunta": ('meu vtk sai so com a malha, sem a solução. eu uso fields = {"solution", "grad"} '
                     "com TPZMatPoisson e TPZVTKGenerator. o que pode ser?"),
        "checks": {
            "nome_certo": _prosa_tem(r'"Solution"'),
            "derivada":   _prosa_tem(r'"Derivative"'),
        },
    },
    {
        "nome": "r_delete_ordem",
        "tipo": "teoria", "receita": None, "programa": False,
        "pergunta": ("My NeoPZ program solves fine but segfaults at the very end. The last lines are:\n"
                     "    delete gmesh;\n    delete cmesh;\n    return 0;\nWhy?"),
        "checks": {
            "cmesh_antes": _prosa_tem(r"delete\s+cmesh[\s\S]*delete\s+gmesh|computational mesh (?:first|before)|"
                                      r"malha computacional (?:primeiro|antes)"),
        },
    },
    {
        "nome": "r_refinou_depois",
        "tipo": "teoria", "receita": None, "programa": False,
        "pergunta": ("refinei a malha geometrica (Divide em todos os elementos) depois de ja ter criado "
                     "a cmesh, resolvi de novo e a solução não mudou nada. por que?"),
        "checks": {
            "recriar": _prosa_tem(r"AutoBuild|recri|rebuild|re-?create|create (?:a )?new|de novo|again"),
        },
    },
    {
        "nome": "r_erro_link",
        "tipo": "teoria", "receita": None, "programa": False,
        "pergunta": ("g++ main.cpp -I$HOME/neopz/include gives: undefined reference to "
                     "`TPZMatPoisson<double>::TPZMatPoisson(int, int)'. The headers are found. What am I missing?"),
        "checks": {
            "linkar": _prosa_tem(r"find_package\s*\(\s*NeoPZ|NeoPZ::pz|-lpz\b|-L\S*lib|link"),
        },
    },
    # ── Trechos de código ─────────────────────────────────────────────────────
    {
        "nome": "r_ordem_por_elemento",
        "tipo": "codigo", "receita": None, "programa": False,
        "pergunta": ("como eu aumento a ordem polinomial so dos elementos perto do canto (0,0), "
                     "deixando o resto com p=1? me mostra o trecho"),
        "checks": {
            "por_elemento":      _tem(r"\bPRefine\s*\(|\bSetPreferredOrder\s*\("),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    {
        "nome": "r_area_por_elemento",
        "tipo": "codigo", "receita": None, "programa": False,
        "pergunta": ("Snippet: loop over the computational elements of a 2D mesh and print the area "
                     "of each one, skipping the boundary elements."),
        "checks": {
            "loop":              _tem(r"ElementVec\s*\(\s*\)|NElements\s*\("),
            "geometria":         _tem(r"Reference\s*\(\s*\)"),
            "medida":            _tem(r"\bVolume\s*\(|\bSideArea\s*\("),
            "pula_contorno":     _tem(r"Dimension\s*\(\s*\)"),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    {
        "nome": "r_integral_solucao",
        "tipo": "codigo", "receita": None, "programa": False,
        "pergunta": "como calculo a integral da solução u no domínio inteiro depois do Solve?",
        "checks": {
            "integra":           _tem(r"\bIntegrate\s*\(|weight|\bw\b\s*\*"),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    {
        "nome": "r_valor_no_ponto",
        "tipo": "codigo", "receita": None, "programa": False,
        "pergunta": "After solving, how do I evaluate the NeoPZ solution at the point (0.3, 0.7)?",
        "checks": {
            "acha_elemento":     _tem(r"FindElement\w*\s*\("),
            "solucao":           _tem(r"\bSolution\s*\(\s*\w+\s*,"),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    {
        "nome": "r_gmres_jacobi",
        "tipo": "codigo", "receita": None, "programa": False,
        "pergunta": ("Show how to solve a non-symmetric NeoPZ system with GMRES preconditioned by "
                     "Jacobi instead of a direct solver."),
        "checks": {
            "gmres":             _tem(r"\bSetGMRES\s*\("),
            "jacobi":            _tem(r"\bSetJacobi\s*\("),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    {
        "nome": "r_imprimir_rigidez",
        "tipo": "codigo", "receita": None, "programa": False,
        "pergunta": "como faço p imprimir a matriz de rigidez global num arquivo pra abrir no matlab?",
        "checks": {
            "print":             _tem(r"\bPrint\s*\("),
            "formato":           _tem(r"\bEMatlabNonZeros\b|\bEMathematicaInput\b|\bEMatrixMarket\b|\bECSV\b"),
            "arquivo":           _tem(r"\bofstream\b"),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    {
        "nome": "r_threads",
        "tipo": "codigo", "receita": None, "programa": False,
        "pergunta": "da pra montar a matriz em paralelo? como uso varias threads na montagem?",
        "checks": {
            "threads":           _tem(r"\bSetNumThreads\s*\("),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    {
        "nome": "r_vetor_solucao",
        "tipo": "codigo", "receita": None, "programa": False,
        "pergunta": ("How do I get the vector of solution coefficients after an.Solve() and check "
                     "that its size matches the number of equations?"),
        "checks": {
            "solution":          _tem(r"\bSolution\s*\(\s*\)"),
            "neq":               _tem(r"\bNEquations\s*\(\s*\)"),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    # ── Programas completos ───────────────────────────────────────────────────
    {
        "nome": "r_projecao_l2",
        "tipo": "codigo", "receita": None, "programa": True,
        "pergunta": ("Write a complete NeoPZ program that projects f(x,y) = sin(pi x) sin(pi y) onto a "
                     "p = 3 H1 space on the unit square with an L2 projection and prints the L2 error "
                     "of the projection."),
        "checks": {
            "l2_projection":     _tem(r"\bTPZL2Projection\b"),
            "regras_semanticas": _sem_avisos_semanticos,
            "compilou":          _compilou,
        },
    },
    {
        "nome": "r_viga_gravidade",
        "tipo": "codigo", "receita": None, "programa": True,
        "pergunta": ("Escreva um programa NeoPZ completo de elasticidade 2D em estado plano de "
                     "deformação numa viga 10 x 1, engastada na borda esquerda, só com peso próprio "
                     "(gravidade em -y), e imprima o maior deslocamento vertical."),
        "checks": {
            "elasticidade":      _tem(r"\bTPZElasticity2D\b"),
            "sem_setelasticity": _nao_tem(r"\bSetElasticity\b"),
            "regras_semanticas": _sem_avisos_semanticos,
            "compilou":          _compilou,
        },
    },
    {
        "nome": "r_poisson_retangulo",
        "tipo": "codigo", "receita": None, "programa": True,
        "pergunta": ("Write a complete NeoPZ program for Laplace's equation on the rectangle [0,2]x[0,1] "
                     "meshed with triangles, p = 2, u = 0 on the left edge, unit outward flux on the "
                     "right edge and insulated top and bottom. Print the number of equations and "
                     "write a VTK file."),
        "checks": {
            "triangulos":        _tem(r"\bETriangular\b|\bETriangle\b"),
            "neumann":           _tem(r"CreateBC\s*\([^;]*,\s*1\s*,"),
            "vtk":               _tem(r"\bTPZVTKGenerator\b"),
            "regras_semanticas": _sem_avisos_semanticos,
            "compilou":          _compilou,
        },
    },
    {
        "nome": "r_darcy_misto_pt",
        "tipo": "codigo", "receita": None, "programa": True,
        "pergunta": ("Faz um programa completo de Darcy misto 2D (fluxo e pressão) usando "
                     "TPZHDivApproxCreator, com pressão 1 na esquerda e 0 na direita e topo e base "
                     "impermeáveis."),
        "checks": {
            "creator":           _tem(r"\bTPZHDivApproxCreator\b"),
            "solver_indefinido": _tem(r"\bELDLt\b|\bELU\b"),
            "sem_cholesky":      _nao_tem(r"\bECholesky\b"),
            "regras_semanticas": _sem_avisos_semanticos,
            "compilou":          _compilou,
        },
    },
    {
        "nome": "r_poisson_cubo_tetra",
        "tipo": "codigo", "receita": None, "programa": True,
        "pergunta": ("Write a complete NeoPZ program that solves -Laplace(u) = 1 in the unit cube meshed "
                     "with tetrahedra, u = 0 on the whole boundary, p = 2, and prints the number of "
                     "equations."),
        "checks": {
            "tetra":             _tem(r"\bETetrahedral\b|\bETetraedro\b|\bETetrahedron\b"),
            "regras_semanticas": _sem_avisos_semanticos,
            "compilou":          _compilou,
        },
    },
]
