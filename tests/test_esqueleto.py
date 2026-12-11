"""Código-esqueleto (pipeline/esqueleto.py), aviso final, limpeza de fontes
internas e argumentos do executor — mudanças da rodada 7.

Rodar:  uv run python -m unittest tests.test_esqueleto -v
"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline import _anotar_falha_final  # noqa: E402
from pipeline.esqueleto import detectar_esqueleto, mensagem_retry  # noqa: E402
from pipeline.execucao import _argumentos_programa  # noqa: E402
from pipeline.limpeza import limpar_vazamentos  # noqa: E402


def cpp(codigo: str) -> str:
    return f"Text.\n\n```cpp\n{codigo}\n```\n"


class TestDetectarEsqueleto(unittest.TestCase):
    def test_busca_comentada_e_funcao_vazia(self):
        r = cpp("TPZGeoEl *LocateElement(TPZGeoMesh *gmesh, const TPZVec<REAL> &x) {\n"
                "    // Placeholder: return nullptr if not found.\n"
                "    return nullptr;\n}\n"
                "void F(TPZGeoEl *gel, TPZInterpolatedElement *intel) {\n"
                "    TPZVec<REAL> qsi(2);\n"
                "    // gel->ComputeLocalCoordinates(x, qsi);\n"
                "    // intel->Shape(qsi, phi);\n}\n")
        achados = detectar_esqueleto(r)
        self.assertTrue(any("LocateElement" in a for a in achados))
        self.assertTrue(any("ComputeLocalCoordinates" in a for a in achados))

    def test_shape_zerado(self):
        r = cpp("void Contribute() {\n  for (int i = 0; i < n; i++) {\n"
                "    STATE dphi_i = 0.;\n    val += fK * dphi_i;\n  }\n}\n")
        self.assertEqual(detectar_esqueleto(r), ["`dphi_i` is set to 0 and never computed"])

    def test_todo_e_argumento_placeholder(self):
        r = cpp("creator.SetHybridType(/* your hybridization type */);\n"
                "// TODO: check how to obtain the equation index\nint a = 1;\n")
        achados = detectar_esqueleto(r)
        self.assertEqual(len(achados), 2)

    def test_falsos_positivos_ficam_de_fora(self):
        r = cpp("int main() {\n"
                "    gRefDBase.InitializeUniformRefPattern(EQuadrilateral);\n"
                "    // or for every element type:\n"
                "    // gRefDBase.InitializeAllUniformRefPatterns();\n"
                "    // an.SetSolver(chol); // would fail on a saddle point\n"
                "    an.Assemble(); // TODO: check name\n"
                "    STATE phi = 0.;\n    Fill(phi, data);\n"
                "    REAL sum = 0.;\n"
                "    return 0;\n}\n"
                "int ClassId() const override { return Hash(\"X\"); }\n")
        self.assertEqual(detectar_esqueleto(r), [])

    def test_chamada_comentada_que_aparece_ativa_nao_conta(self):
        r = cpp("// an.Assemble();\nan.Assemble();\nan.Solve();\n")
        self.assertEqual(detectar_esqueleto(r), [])

    def test_prosa_nao_conta(self):
        self.assertEqual(detectar_esqueleto("Do not write // TODO in your code (call f())."), [])

    def test_mensagem_retry_cita_os_achados(self):
        msg = mensagem_retry(["commented-out call `a->B();`"])
        self.assertIn("a->B()", msg)
        self.assertIn("Never comment calls out", msg)


class TestAvisoEsqueleto(unittest.TestCase):
    def test_esqueleto_ganha_aviso_mesmo_compilando(self):
        res = {"resposta": cpp("int main() {}"), "compilacao": {"status": "ok"},
               "execucao": {"status": "ok"}, "esqueleto": ["function `F` only returns a dummy value"]}
        out = _anotar_falha_final(res)["resposta"]
        self.assertIn("is incomplete", out)
        self.assertIn("`F`", out)

    def test_sem_esqueleto_fica_igual(self):
        res = {"resposta": "x", "compilacao": {"status": "ok"}, "execucao": {"status": "ok"},
               "esqueleto": []}
        self.assertEqual(_anotar_falha_final(res)["resposta"], "x")


class TestLimpezaFontes(unittest.TestCase):
    def test_referencias_no_meio_da_frase(self):
        casos = {
            "Since `Locate` is not part of the visible `TPZGeoMesh` API, scan the elements. Done.\n":
                "Done.\n",
            "Assume `vtk` exists (see the complete recipe above for its setup).\n":
                "Assume `vtk` exists.\n",
            "A custom material, following the verified multiphysics recipe.\n":
                "A custom material.\n",
            "The rest follows the standard Poisson recipe: grid.\n":
                "The rest follows the standard Poisson setup: grid.\n",
        }
        for entrada, esperado in casos.items():
            with self.subTest(entrada=entrada):
                self.assertEqual(limpar_vazamentos(entrada), esperado)


class TestArgumentosPrograma(unittest.TestCase):
    def test_passa_msh_quando_le_argv(self):
        with tempfile.TemporaryDirectory() as tmp:
            pasta = Path(tmp)
            (pasta / "square.msh").write_text("x")
            (pasta / "problem.json").write_text("{}")
            codigo = 'int main(int argc, char *argv[]) { TPZGmshReader r; r.GeometricGmshMesh(argv[1]); }'
            self.assertEqual(_argumentos_programa(codigo, pasta), ["square.msh"])
            codigo_json = 'int main(int argc, char **argv) { std::ifstream in(argv[1]); json::parse(in); } // nlohmann'
            self.assertEqual(_argumentos_programa(codigo_json, pasta), ["problem.json"])
            self.assertEqual(_argumentos_programa("int main() {}", pasta), [])


if __name__ == "__main__":
    unittest.main()
