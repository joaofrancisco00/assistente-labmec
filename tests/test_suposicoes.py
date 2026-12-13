import unittest

from pipeline.prompt import _montar_prompt
from pipeline.suposicoes import (
    INSTRUCAO_SUPOSICOES, e_programa_de_simulacao, faltam_suposicoes,
    pedir_suposicoes, pergunta_traz_dados, perguntou_demais, tem_secao_suposicoes,
)

PROGRAMA = ("```cpp\n#include \"Poisson/TPZMatPoisson.h\"\nint main() {\n"
            "  auto *mat = new TPZMatPoisson<STATE>(1, 2);\n}\n```\n")
COM_SECAO = ("**Assumptions**\n- Domain [0,1]x[0,1]: unit square.\n- K = 1: homogeneous permeability.\n\n"
             + PROGRAMA + "\nSend me the domain, K and the boundary conditions to adapt it.")


class TestSuposicoes(unittest.TestCase):
    def test_pergunta_sem_dados(self):
        for p in ("escreva um código de fluxo de Darcy em H1", "simulate a cantilever beam",
                  "Write a 2D mixed H(div) Darcy simulation", "solve Poisson in 3D with p=2"):
            self.assertFalse(pergunta_traz_dados(p), p)

    def test_pergunta_com_dados(self):
        for p in ("Darcy on [0,2]x[0,1] with K = 5", "elasticity with E = 200 GPa and nu = 0.3",
                  "pressão 10 na esquerda"):
            self.assertTrue(pergunta_traz_dados(p), p)

    def test_pedido_vago_de_simulacao(self):
        for p in ("escreva um código de fluxo de Darcy em H1", "simulate a cantilever beam",
                  "faz um programa que calcula a temperatura numa placa aquecida",
                  "Write a mixed formulation Darcy simulation with NeoPZ"):
            self.assertTrue(pedir_suposicoes(p), p)

    def test_tecnica_teoria_ou_com_dados_nao_pedem(self):
        for p in ("Write a complete C++ program that uses the Gmsh C++ API to create a unit "
                  "square mesh and solve Poisson",
                  "Write a NeoPZ h-convergence study for 2D Poisson",
                  "What is the difference between Darcy in H1 and in H(div)?",
                  "Write a complete NeoPZ program for H1 Darcy flow with K = 5",
                  "Show a snippet that sets the permeability of a Darcy material"):
            self.assertFalse(pedir_suposicoes(p), p)

    def test_instrucao_so_entra_no_prompt_do_pedido_vago(self):
        def prompt(p):
            return _montar_prompt(p, "", "SYSTEM", set(), set())
        self.assertIn(INSTRUCAO_SUPOSICOES.strip(), prompt("simulate a cantilever beam"))
        self.assertNotIn("MISSING PHYSICAL DATA", prompt("Darcy flow program with K = 5 on [0,1]^2"))

    def test_programa_de_simulacao(self):
        self.assertTrue(e_programa_de_simulacao(PROGRAMA))
        self.assertFalse(e_programa_de_simulacao("```cpp\nTPZMatPoisson<STATE> m(1, 2);\n```"))
        self.assertFalse(e_programa_de_simulacao("```cpp\nint main() { TPZGeoMesh g; }\n```"))

    def test_secao_antes_do_codigo(self):
        self.assertTrue(tem_secao_suposicoes(COM_SECAO))
        self.assertTrue(tem_secao_suposicoes("## Assumptions\n- K = 1\n" + PROGRAMA))
        self.assertFalse(tem_secao_suposicoes(PROGRAMA + "\nAssumptions: K = 1"))
        self.assertFalse(tem_secao_suposicoes("The assumptions behind Darcy...\n" + PROGRAMA))

    def test_faltam_suposicoes(self):
        vaga = "write a Darcy flow code"
        self.assertTrue(faltam_suposicoes(vaga, PROGRAMA))
        self.assertFalse(faltam_suposicoes("write a Gmsh mesh reader for Darcy flow", PROGRAMA))
        self.assertFalse(faltam_suposicoes(vaga, COM_SECAO))
        self.assertFalse(faltam_suposicoes("Darcy with K = 5 on [0,1]^2", PROGRAMA))
        self.assertFalse(faltam_suposicoes(vaga, "```cpp\nmat->SetPermeability(1.);\n```"))

    def test_perguntou_demais(self):
        self.assertTrue(perguntou_demais("Darcy with K = 5 on [0,1]^2", COM_SECAO))
        self.assertFalse(perguntou_demais("Darcy with K = 5 on [0,1]^2", PROGRAMA))
        self.assertFalse(perguntou_demais("write a Darcy flow code", COM_SECAO))
        self.assertTrue(perguntou_demais("write a Gmsh mesh reader for Darcy flow", COM_SECAO))


if __name__ == "__main__":
    unittest.main()
