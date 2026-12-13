"""
Conjunto INTEGRACAO_INEDITAS: 10 perguntas novas sobre o NeoPZ junto com
outras bibliotecas (Gmsh, JSON, Eigen, METIS, LAPACK, Pardiso/MUMPS, PyVista).

As 33 perguntas de integracoes (eval_integracoes.py) foram usadas no ajuste
das rodadas anteriores, entao a nota delas e otimista. Este conjunto mede a
mesma area com perguntas que o assistente nunca viu, no jeito real do
laboratorio: metade em portugues, algumas soltas, uma com erro de compilacao
colado. Foi escrito antes de qualquer resposta existir.

Regras iguais as de casos_validacao.py: nao consertar nada mirando uma
pergunta daqui; os checks sao poucos e conservadores (conferidos no fonte do
NeoPZ) e a nota que vale e a da rubrica.

Uso:  uv run evals/eval_integracoes.py --conjunto integracao_ineditas --executar
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from checks_eval import (  # noqa: E402
    _codigo_nao_tem, _compilou, _prosa_tem, _sem_avisos_semanticos, _tem,
)

CASOS_INTEGRACAO_INEDITAS = [
    # ── Gmsh ────────────────────────────────────────────────────────────────
    {
        "nome": "i_gmsh_ler_msh",
        "biblioteca": "gmsh",
        "tipo": "teoria", "receita": None, "programa": False,
        "pergunta": "como eu leio uma malha do gmsh no neopz?",
        "checks": {
            "leitor":            _prosa_tem(r"\bTPZGmshReader\b"),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    {
        "nome": "i_gmsh_physical_groups",
        "biblioteca": "gmsh",
        "tipo": "codigo", "receita": None, "programa": True,
        "pergunta": ("Write a complete program that creates an L-shaped domain "
                     "[0,1]x[0,1] minus [0.5,1]x[0.5,1] with the Gmsh C++ API, with a physical "
                     "group for the domain and one for the whole boundary, writes it to lshape.msh, "
                     "reads it with NeoPZ and solves -Laplace(u) = 1 with u = 0 on the boundary, "
                     "printing the number of equations."),
        "checks": {
            "gmsh_api":          _tem(r"gmsh::model"),
            "leitor":            _tem(r"\bTPZGmshReader\b"),
            "regras_semanticas": _sem_avisos_semanticos,
            "compilou":          _compilou,
        },
    },
    # ── JSON ────────────────────────────────────────────────────────────────
    {
        "nome": "i_json_comentario_erro",
        "biblioteca": "json",
        "tipo": "teoria", "receita": None, "programa": False,
        "pergunta": ("meu json com comentário não abre, dá isso aqui:\n"
                     "terminate called after throwing an instance of 'nlohmann::json_abi_v3_11_2::"
                     "detail::parse_error'\n  what():  [json.exception.parse_error.101] parse error at "
                     "line 3, column 5: syntax error while parsing object key - invalid literal; "
                     "last read: '/'\ncomo resolvo?"),
        "checks": {
            "ignore_comments":   _prosa_tem(r"ignore_comments|parse\s*\([^)]*,\s*(?:nullptr|NULL)\s*,\s*\w+\s*,\s*true"),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    {
        "nome": "i_json_lista_bcs",
        "biblioteca": "json",
        "tipo": "codigo", "receita": None, "programa": False,
        "pergunta": ("Snippet: my input.json has a \"boundary_conditions\" array where each entry has "
                     "\"matid\", \"type\" (0 Dirichlet, 1 Neumann) and \"value\". Loop over it with "
                     "nlohmann::json and create one TPZMatPoisson boundary condition per entry."),
        "checks": {
            "createbc":          _tem(r"CreateBC\s*\("),
            "json":              _tem(r"nlohmann|\bjson\b"),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    # ── Eigen ───────────────────────────────────────────────────────────────
    {
        "nome": "i_eigen_autovalores_densos",
        "biblioteca": "eigen",
        "tipo": "codigo", "receita": None, "programa": True,
        "pergunta": ("Escreva um programa completo que monta a matriz de rigidez de um Poisson 2D "
                     "pequeno no NeoPZ (TPZFStructMatrix, malha 4x4, p=1), copia para uma "
                     "Eigen::MatrixXd e imprime os 3 menores autovalores com "
                     "Eigen::SelfAdjointEigenSolver."),
        "checks": {
            "eigen_solver":      _tem(r"SelfAdjointEigenSolver"),
            "densa":             _tem(r"\bTPZFStructMatrix\b"),
            "regras_semanticas": _sem_avisos_semanticos,
            "compilou":          _compilou,
        },
    },
    # ── METIS ───────────────────────────────────────────────────────────────
    {
        "nome": "i_metis_banda",
        "biblioteca": "metis",
        "tipo": "teoria", "receita": None, "programa": False,
        "pergunta": ("o skyline do meu problema 3D está ficando enorme e lento. renumerar com o "
                     "METIS ajuda? como eu ligo isso no TPZLinearAnalysis?"),
        "checks": {
            "renumeracao":       _prosa_tem(r"SetRenumber|TPZMetis|Renumber"),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    # ── LAPACK ──────────────────────────────────────────────────────────────
    {
        "nome": "i_lapack_autovetores",
        "biblioteca": "lapack",
        "tipo": "codigo", "receita": None, "programa": False,
        "pergunta": ("Snippet: I already have the global stiffness K and mass M as TPZFMatrix<STATE>. "
                     "Use TPZLapackEigenSolver to get the eigenvalues AND the eigenvectors of "
                     "K x = lambda M x, and print the first eigenvector."),
        "checks": {
            "lapack":            _tem(r"\bTPZLapackEigenSolver\b"),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    # ── Pardiso / MUMPS ─────────────────────────────────────────────────────
    {
        "nome": "i_pardiso_aqui",
        "biblioteca": "pardiso",
        "tipo": "teoria", "receita": None, "programa": False,
        "pergunta": ("dá pra usar o pardiso aqui? hoje eu faço:\n"
                     "TPZSkylineStructMatrix<STATE> strmat(cmesh);\n"
                     "an.SetStructuralMatrix(strmat);\n"
                     "TPZStepSolver<STATE> step; step.SetDirect(ELDLt); an.SetSolver(step);"),
        "checks": {
            "esparsa":           _prosa_tem(r"\bTPZSS?pStructMatrix\b"),
            "mkl":               _prosa_tem(r"\bMKL\b"),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    {
        "nome": "i_mumps_nao_simetrico",
        "biblioteca": "pardiso",
        "tipo": "teoria", "receita": None, "programa": False,
        "pergunta": ("My convection-diffusion system is non-symmetric. NeoPZ was built with MKL. "
                     "Which structural matrix and decomposition should I use so that the sparse "
                     "direct solver handles it, and what changes compared with the symmetric case?"),
        "checks": {
            "nao_simetrica":     _prosa_tem(r"\bTPZSpStructMatrix\b"),
            "lu":                _prosa_tem(r"\bELU\b"),
            "sem_cholesky":      _codigo_nao_tem(r"SetDirect\s*\(\s*ECholesky"),
            "regras_semanticas": _sem_avisos_semanticos,
        },
    },
    # ── PyVista ─────────────────────────────────────────────────────────────
    {
        "nome": "i_pyvista_serie_tempo",
        "biblioteca": "pyvista",
        "tipo": "teoria", "receita": None, "programa": False,
        "pergunta": ("meu programa transiente grava heat.0.vtk, heat.1.vtk, ... com o "
                     "TPZVTKGenerator. como eu faço no python com pyvista um gráfico do valor "
                     "máximo do campo Solution ao longo dos passos?"),
        "checks": {
            "pyvista":           _prosa_tem(r"pyvista|\bpv\.read\b"),
            "solution":          _prosa_tem(r"[\"']Solution[\"']"),
        },
    },
]
