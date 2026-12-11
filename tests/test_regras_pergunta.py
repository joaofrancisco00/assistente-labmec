"""
Regras semânticas que comparam o código com o PEDIDO (campo `pergunta` em
pipeline/rules/semantic.yaml).

Caso real do benchmark (espaco_hdiv): pedido de espaço H(div), resposta com a
receita da projeção L2 (TPZL2Projection + SetAllCreateFunctionsContinuous).
Compila e é coerente em si mesma — só a comparação com o pedido revela o erro.

Rodar:  python3 -m unittest discover -s tests -v
"""
import io
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pipeline
from pipeline.semantic_check import validar_semantica
from test_pipeline import _DBFalso, _LLMFalso

PEDIDO_HDIV = ("Write C++ code with NeoPZ that creates a computational mesh with an H(div) "
               "approximation space of order 2 on a 2D quadrilateral geometric mesh.")
CODIGO_CONTINUO = ("```cpp\nauto *cmesh = new TPZCompMesh(gmesh);\ncmesh->SetDefaultOrder(2);\n"
                   "cmesh->SetAllCreateFunctionsContinuous();\n"
                   "auto *mat = new TPZL2Projection<STATE>(1, 2);\n```\n")
CODIGO_HDIV = CODIGO_CONTINUO.replace("SetAllCreateFunctionsContinuous", "SetAllCreateFunctionsHDiv")


def _avisos(codigo, pergunta):
    return validar_semantica(codigo, pergunta)


class TestPedidoHDiv(unittest.TestCase):
    def test_espaco_continuo_para_pedido_hdiv_e_reprovado(self):
        avisos = _avisos(CODIGO_CONTINUO, PEDIDO_HDIV)
        self.assertEqual(len(avisos), 1)
        self.assertIn("H(div)", avisos[0])

    def test_codigo_hdiv_passa(self):
        self.assertEqual(_avisos(CODIGO_HDIV, PEDIDO_HDIV), [])

    def test_variantes_de_escrita_do_pedido(self):
        for pedido in ("Create an HDiv space", "create a hdiv mesh", "use an H-div space"):
            with self.subTest(pedido=pedido):
                self.assertTrue(_avisos(CODIGO_CONTINUO, pedido))

    def test_pergunta_explicativa_nao_dispara(self):
        self.assertEqual(_avisos(CODIGO_CONTINUO, "What is the H(div) space in NeoPZ?"), [])

    def test_sem_pergunta_regras_de_pedido_nao_valem(self):
        self.assertEqual(_avisos(CODIGO_CONTINUO, None), [])


class TestPedido3D(unittest.TestCase):
    PEDIDO = "Write complete C++ code with NeoPZ to solve a 3D Poisson problem."

    def test_dim_2_em_pedido_3d_e_reprovado(self):
        for decl in ("constexpr int dim{2};", "const int dim = 2;"):
            with self.subTest(decl=decl):
                self.assertTrue(_avisos(f"```cpp\n{decl}\n```", self.PEDIDO))

    def test_dim_3_e_dimensao_de_contorno_passam(self):
        codigo = "```cpp\nconstexpr int dim{3};\nconst int dimBC = 2;\n```"
        self.assertEqual(_avisos(codigo, self.PEDIDO), [])

    def test_pedido_2d_nao_dispara(self):
        self.assertEqual(_avisos("```cpp\nconstexpr int dim{2};\n```", "Solve a 2D Poisson problem"), [])


class TestPedidoMisto(unittest.TestCase):
    def test_formulacao_mista_sem_malha_multifisica_e_reprovada(self):
        codigo = "```cpp\nauto *cmesh = new TPZCompMesh(gmesh);\ncmesh->AutoBuild();\n```"
        avisos = _avisos(codigo, "Solve the Poisson problem with a mixed formulation")
        self.assertTrue(any("TPZMultiphysicsCompMesh" in a for a in avisos), avisos)

    def test_pergunta_comparativa_nao_dispara(self):
        codigo = "```cpp\nauto *cmesh = new TPZCompMesh(gmesh);\ncmesh->AutoBuild();\n```"
        for pergunta in ("Qual a diferença entre resolver Darcy em H1 (TPZDarcyFlow) e na "
                         "formulação mista (TPZMixedDarcyFlow)?",
                         "Compare solving Darcy in H1 vs the mixed formulation"):
            with self.subTest(pergunta=pergunta):
                self.assertEqual(_avisos(codigo, pergunta), [])

    def test_condicoes_de_contorno_mistas_nao_sao_formulacao_mista(self):
        codigo = "```cpp\nauto *cmesh = new TPZCompMesh(gmesh);\ncmesh->AutoBuild();\n```"
        self.assertEqual(_avisos(codigo, "Solve Poisson with mixed boundary conditions"), [])


class TestPedidoPoisson(unittest.TestCase):
    PEDIDO = ("Write complete C++ code with NeoPZ to solve a 3D Poisson problem "
              "on a unit cube meshed with hexahedra.")
    ELASTICIDADE = "```cpp\nauto *mat = new TPZElasticity3D(1, E, nu, force);\n```"
    POISSON = "```cpp\nauto *mat = new TPZMatPoisson<STATE>(1, 3);\n```"

    def test_material_de_elasticidade_em_pedido_poisson_e_reprovado(self):
        # Caso real do benchmark poisson_3d_hexaedros: o material de
        # elasticidade compilava e passava — só a comparação com o pedido
        # revela o erro
        avisos = _avisos(self.ELASTICIDADE, self.PEDIDO)
        self.assertTrue(any("TPZMatPoisson" in a for a in avisos), avisos)

    def test_material_poisson_passa(self):
        self.assertEqual(_avisos(self.POISSON, self.PEDIDO), [])

    def test_pedido_de_elasticidade_nao_dispara(self):
        self.assertEqual(_avisos(self.ELASTICIDADE,
                                 "Solve a 3D linear elasticity problem"), [])


class TestRazaoDePoisson(unittest.TestCase):
    # "Poisson's ratio" / "coeficiente de Poisson" num pedido de
    # elasticidade NÃO é pedido de problema de Poisson — a regra mandava
    # trocar TPZElasticity2D por TPZMatPoisson num código correto.
    ELAST2D = "```cpp\nauto *mat = new TPZElasticity2D(1, 1000., 0.3, 0., 0., 1);\n```"

    def test_razao_de_poisson_em_pedido_de_elasticidade_nao_dispara(self):
        for pergunta in (
                "2D elasticity with Young modulus 1000 and Poisson's ratio 0.3",
                "2D elasticity with Young modulus 1000 and Poisson ratio 0.3",
                "elasticidade com coeficiente de Poisson 0.3"):
            with self.subTest(pergunta=pergunta):
                self.assertEqual(_avisos(self.ELAST2D, pergunta), [])

    def test_pedido_de_poisson_de_verdade_continua_disparando(self):
        self.assertTrue(_avisos(self.ELAST2D, "Solve a Poisson problem"))

    def test_equacao_de_poisson_sobrevive_ao_filtro(self):
        # a menção "Poisson equation" sobrevive ao pergunta_ignorar —
        # só a "Poisson's ratio" é removida
        avisos = _avisos(self.ELAST2D,
                         "Solve the Poisson equation for a plate with Poisson's ratio 0.3")
        self.assertTrue(any("TPZMatPoisson" in a for a in avisos), avisos)


class TestMalhaMisturadaAlternativa(unittest.TestCase):
    def test_hdiv_creator_sem_buildmultiphysics_passa(self):
        # TPZHDivApproxCreator::CreateApproximationSpace() monta a malha
        # multifísica internamente — exigir BuildMultiphysicsSpace era falso
        # positivo para esse caminho
        codigo = ("```cpp\nauto *mat = new TPZMixedDarcyFlow(1, 2);\n"
                  "TPZHDivApproxCreator creator(gmesh);\n"
                  "auto *cmesh = creator.CreateApproximationSpace();\n"
                  "stepsolver.SetDirect(ELDLt);\n```\n")
        self.assertEqual(_avisos(codigo, None), [])


class TestPedidoDarcyH1(unittest.TestCase):
    PEDIDO = ("Write complete C++ code with NeoPZ to solve a 2D Darcy "
              "problem in the H1 space.")
    HIBRIDO = "```cpp\nauto *mat = new TPZHybridDarcyFlow(1, 2);\n```"
    MISTO = "```cpp\nauto *mat = new TPZMixedDarcyFlow(1, 2);\n```"

    def test_material_hibrido_em_pedido_h1_e_reprovado(self):
        # Caso real do benchmark darcy_h1_2d: o modelo escolheu
        # TPZHybridDarcyFlow e ficou preso tentando SetConstantPermeability
        avisos = _avisos(self.HIBRIDO, self.PEDIDO)
        self.assertTrue(any("TPZDarcyFlow" in a for a in avisos), avisos)

    def test_pedido_misto_nao_dispara(self):
        # a regra do H1 não pode disparar num pedido de formulação mista —
        # o snippet ainda acusa as regras de malha multifísica (válidas),
        # só o aviso que manda trocar para TPZDarcyFlow não pode aparecer
        avisos = _avisos(self.MISTO,
                         "Solve a 2D Darcy problem in the mixed formulation")
        self.assertFalse(any("H1 space" in a for a in avisos), avisos)


class TestPedido1D(unittest.TestCase):
    PEDIDO = "Como resolvo um problema de Poisson 1D no intervalo [0,1] com NeoPZ?"

    def test_creategeomeshongrid_em_pedido_1d_e_reprovado(self):
        codigo = "```cpp\nauto *gmesh = TPZGeoMeshTools::CreateGeoMeshOnGrid(1, minX, maxX, matIds, nDivs, MMeshType::EOned, true);\n```"
        avisos = _avisos(codigo, self.PEDIDO)
        self.assertTrue(any("CreateGeoMeshOnGrid" in a for a in avisos), avisos)

    def test_malha_manual_1d_passa(self):
        codigo = "```cpp\nint64_t elIdx = -1;\ngmesh->CreateGeoElement(EOned, nodeIndices, 1, elIdx);\n```"
        self.assertEqual(_avisos(codigo, self.PEDIDO), [])

    def test_pedido_2d_nao_dispara(self):
        codigo = "```cpp\nauto *gmesh = TPZGeoMeshTools::CreateGeoMeshOnGrid(2, minX, maxX, matIds, nDivs, MMeshType::EQuadrilateral, true);\n```"
        self.assertEqual(_avisos(codigo, "Solve a 2D Poisson problem"), [])


class TestBCDuplicada(unittest.TestCase):
    def test_createbc_com_mesmo_id_e_reprovado(self):
        codigo = (
            "```cpp\n"
            "auto *bc1 = mat->CreateBC(mat, EBC, 0, val1, val2);\n"
            "auto *bc2 = mat->CreateBC(mat, EBC, 1, val1, val2);\n"
            "```\n"
        )
        avisos = _avisos(codigo, None)
        self.assertTrue(any("distinct material ID" in a for a in avisos), avisos)

    def test_createbc_com_ids_distintos_passa(self):
        codigo = (
            "```cpp\n"
            "auto *bc1 = mat->CreateBC(mat, EBCLeft, 0, val1, val2);\n"
            "auto *bc2 = mat->CreateBC(mat, EBCRight, 1, val1, val2);\n"
            "```\n"
        )
        self.assertEqual(_avisos(codigo, None), [])


class TestPerguntasDeDebugEComparacao(unittest.TestCase):
    def test_pergunta_debug_nao_dispara_regra_de_programa_completo(self):
        codigo = (
            "```cpp\n"
            "auto *mat = new TPZElasticity2D(1);\n"
            "mat->SetElasticity(1000., 0.3);\n"
            "```\n"
        )
        pergunta = ("My 2D elasticity program exits with 0 but SigmaX is zero. "
                    "I used new TPZElasticity2D(1) + SetElasticity. What is the bug?")
        self.assertEqual(_avisos(codigo, pergunta), [])

    def test_pergunta_comparativa_nao_dispara_regra_sem_campo_pergunta(self):
        codigo = (
            "```cpp\n"
            "auto *mat1 = new TPZDarcyFlow(1, 2);\n"
            "auto *mat2 = new TPZMixedDarcyFlow(1, 2);\n"
            "```\n"
        )
        pergunta = "Compare TPZDarcyFlow, TPZMixedDarcyFlow, and TPZHybridDarcyFlow in NeoPZ."
        self.assertEqual(_avisos(codigo, pergunta), [])


class TestNovasRegrasSemanticas(unittest.TestCase):
    def test_auto_precondicionador_em_stepsolver_e_reprovado(self):
        codigo = (
            "```cpp\n"
            "TPZStepSolver<STATE> step;\n"
            "step.SetGMRES(1000, 30, step, 1e-10, 0);\n"
            "```\n"
        )
        avisos = _avisos(codigo, "Show a GMRES snippet")
        self.assertTrue(any("own preconditioner" in a for a in avisos), avisos)

    def test_precondicionador_separado_em_stepsolver_passa(self):
        codigo = (
            "```cpp\n"
            "TPZStepSolver<STATE> precond;\n"
            "precond.SetJacobi(1, 0.0, 0);\n"
            "TPZStepSolver<STATE> step;\n"
            "step.SetGMRES(1000, 30, precond, 1e-10, 0);\n"
            "```\n"
        )
        self.assertEqual(_avisos(codigo, "Show a GMRES snippet"), [])

    def test_postprocesserror_com_vetor_vazio_e_reprovado(self):
        codigo = (
            "```cpp\n"
            "TPZVec<REAL> errors;\n"
            "an.PostProcessError(errors);\n"
            "```\n"
        )
        avisos = _avisos(codigo, "Compute L2 error")
        self.assertTrue(any("Pre-allocate" in a for a in avisos), avisos)

    def test_postprocesserror_com_vetor_prealocado_passa(self):
        codigo = (
            "```cpp\n"
            "TPZManVector<REAL, 3> errors(3, 0.0);\n"
            "an.PostProcessError(errors, false);\n"
            "```\n"
        )
        self.assertEqual(_avisos(codigo, "Compute L2 error"), [])

    def test_definegraphmesh_legado_em_codigo_e_reprovado(self):
        codigo = (
            "```cpp\n"
            "an.DefineGraphMesh(2, scalnames, vecnames, \"out\");\n"
            "an.PostProcess(1, 2);\n"
            "```\n"
        )
        avisos = _avisos(codigo, "Write a snippet to export VTK")
        self.assertTrue(any("TPZVTKGenerator" in a for a in avisos), avisos)

    def test_evaluateerror_direto_em_codigo_e_reprovado(self):
        codigo = (
            "```cpp\n"
            "TPZManVector<REAL, 3> errors(3, 0.0);\n"
            "cmesh->EvaluateError(exactSol, errors, false);\n"
            "```\n"
        )
        avisos = _avisos(codigo, "Compute exact L2 error")
        self.assertTrue(any("PostProcessError" in a for a in avisos), avisos)


class TestPedidoNoLoop(unittest.TestCase):
    def test_retry_recebe_a_divergencia_com_o_pedido(self):
        llm = _LLMFalso(CODIGO_CONTINUO, CODIGO_HDIV)
        with patch.object(pipeline, "_compilar_codigo",
                          return_value={"status": "ok", "erros": [], "ignorados": 0}), \
             patch.object(pipeline.time, "sleep"), \
             redirect_stdout(io.StringIO()):
            r = pipeline.gerar_codigo(PEDIDO_HDIV, llm=llm, headers_db=_DBFalso(),
                                      examples_db=_DBFalso(), whitelist=set(),
                                      headers_whitelist=set(), system_base="sistema")
        self.assertIn("SEMANTIC ERROR", llm.prompts[1])
        self.assertIn("H(div)", llm.prompts[1])
        self.assertTrue(r["valido"])
        self.assertEqual(r["tentativas"], 2)


if __name__ == "__main__":
    unittest.main()
