import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "evals"))
import relatorio_consultas as rc  # noqa: E402


class TestRelatorioConsultas(unittest.TestCase):
    def test_conta_classes_e_marca_sem_card(self):
        registros = [{"consultas_detalhe": ["listar_metodos(TPZVec)", "assinatura(TPZGeoEl, X)"]},
                     {"consultas_detalhe": ["buscar_card(TPZVec)", "listar_metodos(TPZFoo)"]},
                     {}]
        consultas = rc.consultas_dos_registros(registros)
        self.assertEqual(len(consultas), 4)
        resumo = rc.resumir(consultas, cards={"TPZVec"}, classes_neopz={"TPZVec", "TPZGeoEl"})
        self.assertEqual(resumo[0], ("TPZVec", 2, True, True))
        self.assertIn(("TPZGeoEl", 1, False, True), resumo)
        self.assertIn(("TPZFoo", 1, False, False), resumo)


if __name__ == "__main__":
    unittest.main()
