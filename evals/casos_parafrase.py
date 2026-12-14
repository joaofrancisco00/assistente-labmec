"""
Conjunto PARAFRASE: as perguntas de programa dos conjuntos de desenvolvimento
(integracoes e validacao) escritas de outro jeito, com os mesmos checks.

Mede a memoria de respostas aprovadas (pipeline/memoria.py): quando uma
resposta a uma pergunta parecida foi aprovada, a nova pergunta deve se sair
melhor; sem memoria, este conjunto mede o mesmo que os originais. A memoria
e montada so a partir dos conjuntos de desenvolvimento, nunca dos de medicao
(ineditas2, reserva, uso_real).

Uso:  uv run evals/eval_integracoes.py --conjunto parafrase --executar
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from casos_validacao import CASOS_VALIDACAO  # noqa: E402

PARAFRASES = {
    "gmsh_api": ("I need a C++ code that generates a unit square with the gmsh.h API, tags the "
                 "interior and the boundary as physical groups, saves the .msh, loads it into NeoPZ "
                 "via TPZGmshReader and solves Poisson in 2D. Full program please."),
    "json_problem_data": ("Full NeoPZ program: 2D Darcy (H1) where everything comes from problem.json "
                          "(read with nlohmann::json): number of divisions, polynomial order, "
                          "permeability, source and boundary conditions. Then solve it."),
    "autovalores_lapack": ("Using TPZLapackEigenSolver, compute the lowest eigenvalues of the Dirichlet "
                           "Laplacian on [0,1]^2 as the generalized problem K x = lambda M x. "
                           "Complete NeoPZ program."),
    "eigen3_interop": ("Complete NeoPZ code: assemble 2D Poisson, export the TPZFMatrix stiffness and the "
                       "right-hand side to Eigen::MatrixXd, solve with Eigen3 and compare against the "
                       "NeoPZ solution."),
    "gmsh_em_memoria": ("Create the unit square with the Gmsh C++ API and hand it to NeoPZ as a "
                        "TPZGeoMesh in memory (no .msh written or read), then solve 2D Poisson. "
                        "Give me the complete program."),
    "material_multifisico": ("I want to implement my own mixed Poisson material in NeoPZ, derived from "
                             "TPZMatCombinedSpacesT, with H(div) flux and L2 pressure: Contribute, "
                             "ContributeBC and error computation, and use it on the unit square."),
    "laco_tempo_newton": ("NeoPZ program for u_t - div((1+u^2) grad u) = f: backward Euler in time, "
                          "a Newton iteration I write myself at every step, and the previous step "
                          "kept in the material's memory."),
    "convergencia_analitica": ("h-convergence study in NeoPZ for 2D Poisson with TLaplaceExample1 from "
                               "TPZAnalyticSolution: print the L2 and H1 errors and the convergence "
                               "rates for p = 1 and p = 2."),
    "refinamento_refpattern": ("Quadrilateral mesh in NeoPZ: refine it uniformly, then refine locally "
                               "close to a curve with refinement patterns (gRefDBase), and solve "
                               "Poisson on the result, which has hanging nodes. Write the program."),
    "v_malha_1d": ("Complete NeoPZ program: 1D mesh of 10 elements on [0,1], solve -u'' = 1 with "
                   "u(0) = u(1) = 0, and compare u(0.5) with the exact 0.125."),
    "v_elasticidade_3d": ("Unit cube, hexahedra, 3D linear elasticity in NeoPZ: clamp the x = 0 face, "
                          "apply self-weight and export the displacement to VTK. Complete program."),
    "v_placa_tracao": ("Plane stress with TPZElasticity2D on the plate [0,2]x[0,1]: left side fixed, "
                       "uniform traction pulling the right side. Complete NeoPZ program that prints "
                       "the largest horizontal displacement."),
    "v_darcy_misto_condensado": ("Complete NeoPZ program: mixed Darcy on the unit square with "
                                 "TPZMixedDarcyFlow and TPZHDivApproxCreator, static condensation "
                                 "enabled, flux and pressure written to VTK."),
    "v_conveccao_difusao": ("preciso de um programa neopz completo para -k lap(u) + b.grad(u) = 1 no "
                            "quadrado unitario (estacionario, 2D), u = 0 no contorno, k = 0.01, "
                            "b = (1,0). tem material pronto pra isso ou tenho que escrever um?"),
    "v_dominio_l": ("quero o programa completo de Poisson no L [0,2]x[0,2] sem o quadrado [1,2]x[1,2]: "
                    "malha feita a mao com 3 quadrilaterais (nos e elementos), 3 refinamentos "
                    "uniformes, f = 1 e u = 0 na fronteira."),
}


def casos_parafrase(casos_integracoes: list) -> list:
    por_nome = {c["nome"]: c for c in list(casos_integracoes) + CASOS_VALIDACAO}
    return [dict(por_nome[nome], nome=f"p_{nome}", pergunta=pergunta)
            for nome, pergunta in PARAFRASES.items()]
