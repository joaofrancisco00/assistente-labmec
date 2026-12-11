"""Aviso ao usuário quando o código final não compila ou cai (pipeline._anotar_falha_final).

Rodar:  uv run python -m unittest tests.test_aviso_falha -v
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline import _anotar_falha_final as anotar  # noqa: E402

RESPOSTA = "```cpp\nint main() {}\n```\n\nThe program solves Poisson."


class TestAvisoFalha(unittest.TestCase):
    def _res(self, compilacao, execucao="nao_executada"):
        return {"resposta": RESPOSTA, "compilacao": {"status": compilacao},
                "execucao": {"status": execucao}}

    def test_nao_compilou_ganha_aviso(self):
        out = anotar(self._res("erros"))["resposta"]
        self.assertTrue(out.startswith(RESPOSTA))
        self.assertIn("did not compile", out)

    def test_crash_ganha_aviso(self):
        self.assertIn("crashed", anotar(self._res("ok", "crash"))["resposta"])

    def test_ok_e_indisponivel_ficam_iguais(self):
        for comp, exe in (("ok", "ok"), ("ok", "nao_executada"), ("indisponivel", "nao_executada"),
                          ("sem_codigo", "nao_executada")):
            with self.subTest(comp=comp, exe=exe):
                self.assertEqual(anotar(self._res(comp, exe))["resposta"], RESPOSTA)

    def test_aviso_nao_duplica(self):
        uma = anotar(self._res("erros"))
        self.assertEqual(anotar(uma)["resposta"], uma["resposta"])


if __name__ == "__main__":
    unittest.main()
