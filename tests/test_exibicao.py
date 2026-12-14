import unittest

from pipeline.exibicao import para_exibicao


class TestExibicao(unittest.TestCase):
    def test_bloco_cpp_vira_c_so_na_cerca(self):
        texto = "Use it:\n\n```cpp\n#include \"pzgmesh.h\"\nstd::string s = \"```cpp\";\n```\n\n```CMake\nx\n```"
        saida = para_exibicao(texto)
        self.assertIn("\n```c\n#include", saida)
        self.assertIn('"```cpp"', saida)      # texto dentro do codigo nao muda
        self.assertIn("```CMake", saida)      # outras linguagens ficam
        for tag in ("c++", "cxx", "hpp", "CPP"):
            self.assertEqual(para_exibicao(f"```{tag}\nx\n```"), "```c\nx\n```")

    def test_sem_codigo_nao_muda(self):
        self.assertEqual(para_exibicao("TPZGeoNode is a node."), "TPZGeoNode is a node.")


if __name__ == "__main__":
    unittest.main()
