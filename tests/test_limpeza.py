"""Limpeza do texto interno do pipeline na resposta final (pipeline/limpeza.py).

Rodar:  python3 -m unittest tests.test_limpeza -v
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.limpeza import limpar_vazamentos as L

COD = "```cpp\nint main() { return 0; }\n```"


class TestLimpeza(unittest.TestCase):
    def test_paragrafo_inicial_do_retry_sai(self):
        r = ("The flagged issue is that `gmsh::initialize()` must come first.\n\n"
             "Below is the program.\n\n" + COD)
        self.assertEqual(L(r), "Below is the program.\n\n" + COD)

    def test_compilador_no_inicio_sai(self):
        r = "The compiler could not find `TPZLogger` because...\n\n" + COD
        self.assertEqual(L(r), COD)

    def test_fixes_applied_vira_notes_e_itens_de_troca_saem(self):
        r = (COD + "\n\n**Fixes applied:**\n\n"
             "1. **`#include \"pzlog.h\"`** — required for TPZLogger.\n"
             "2. **`mat->GetDefaultMemory() = m;`** → **`mat->SetDefaultMem(m);`**\n")
        out = L(r)
        self.assertIn("**Notes:**", out)
        self.assertIn("required for TPZLogger", out)
        self.assertNotIn("GetDefaultMemory", out)
        self.assertNotIn("Fixes", out)

    def test_contexto_e_inalterado(self):
        r = ("Here is an example following the exact API from the provided context.\n\n"
             + COD + "\nEverything else is kept unchanged.\n")
        out = L(r)
        self.assertNotIn("context", out)
        self.assertNotIn("Everything else", out)
        self.assertIn("following the exact API.", out)

    def test_todo_check_name_no_codigo(self):
        r = ("```cpp\n// TODO: check name — X is not in the provided context.\n"
             "int x = 0; // TODO: check name\nint main() {}\n```")
        out = L(r)
        self.assertNotIn("TODO", out)
        self.assertIn("int x = 0;", out)

    def test_falsos_positivos_ficam(self):
        r = ("TPZFNMatrix is a fixed-size matrix.\n\n"
             "**Fix:** zero `Rhs()` before assembling again.\n\n"
             "```cpp\nstd::cout << std::fixed << 1.0;\n```\n")
        self.assertEqual(L(r), r)

    def test_codigo_nunca_perde_conteudo(self):
        r = "The flagged issue is X.\n\n```cpp\n// The flagged issue is in the comment\nint a;\n```"
        self.assertIn("// The flagged issue is in the comment", L(r))

    def test_citacao_de_fonte_interna_sai(self):
        r = ("No. The default is `+1`.\n\n"
             "This is documented in the `TPZMatPoisson` API card and confirmed by the convergence recipe.\n"
             "This is stated explicitly in the documentation: *never ECholesky*.\n\n"
             "According to the documentation, `gRefDBase` must be initialized first.\n\n"
             "The reason is documented in the \"Common mistakes\" section:\n\n"
             "**Key fix:** call `gmsh::initialize()` first.\n\n" + COD)
        out = L(r)
        for vazado in ("API card", "documentation", "Common mistakes", "Key fix"):
            self.assertNotIn(vazado, out)
        self.assertIn("`gRefDBase` must be initialized first.", out)
        self.assertIn("The reason:", out)
        self.assertIn("**Important:** call", out)
        self.assertIn(COD, out)

    def test_frase_comum_com_documentation_fica(self):
        r = "This is the documentation of your own code; keep it.\n"
        self.assertEqual(L(r), r)
    def test_frase_sobre_o_contexto_sai(self):
        r = ("No. The visible declaration of `TPZMatPoisson` does not include a convection term, "
             "so k = 0.01 cannot be set. Derive your own material.\n\n"
             "- The provided class declarations do not include `FindElement`.\n"
             "- Use `pzgmesh.h` for the mesh.\n\n"
             "```cpp\n// requires a method not declared in the provided API.\nint a = 1;\n```")
        out = L(r)
        self.assertNotIn("declaration", out)
        self.assertNotIn("provided", out)
        self.assertIn("No. Derive your own material.", out)
        self.assertIn("- Use `pzgmesh.h` for the mesh.", out)
        self.assertIn("int a = 1;", out)

    def test_ponto_dentro_de_nome_nao_corta_a_frase(self):
        r = "Check `pzgmesh.h` and k = 0.01 here. The rest stays.\n"
        self.assertEqual(L(r), r)


if __name__ == "__main__":
    unittest.main()
