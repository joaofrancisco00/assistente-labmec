import unittest

from pipeline.compilation import _extrair_blocos_codigo, cercar_codigo_solto


class TestCercarCodigoSolto(unittest.TestCase):
    PROGRAMA = '#include "pzgmesh.h"\n\nint f() {\n    return 1;\n}\n\nint main() {\n    return f();\n}\n'

    def test_programa_cru_ganha_cercas(self):
        resposta = self.PROGRAMA + "\nThe program builds a mesh.\n"
        cercada = cercar_codigo_solto(resposta)
        self.assertTrue(cercada.startswith("```cpp\n#include"))
        self.assertIn("}\n```\n\nThe program builds a mesh.", cercada)
        self.assertIn("int main()", _extrair_blocos_codigo(cercada))

    def test_trecho_sem_main_tambem_ganha_cercas(self):
        cercada = cercar_codigo_solto('#include "pzgmesh.h"\nvoid f(TPZGeoMesh *g) {\n    g->Print();\n}\nThis prints it.')
        self.assertTrue(cercada.startswith("```cpp\n") and "}\n```\nThis prints it." in cercada)

    def test_texto_antes_fica_fora_do_bloco(self):
        cercada = cercar_codigo_solto("Here it is:\n" + self.PROGRAMA)
        self.assertTrue(cercada.startswith("Here it is:\n```cpp\n"))

    def test_respostas_ja_cercadas_ou_sem_programa_ficam_iguais(self):
        for resposta in ("```cpp\n" + self.PROGRAMA + "```\n",
                         "Use `#include \"pzgmesh.h\"` at the top.",
                         '#include "pzgmesh.h"\nint x = 1;\n', "", None):
            self.assertEqual(cercar_codigo_solto(resposta), resposta)


if __name__ == "__main__":
    unittest.main()
