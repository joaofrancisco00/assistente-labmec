import os
import unittest
from unittest import mock

from pipeline import consultas

METODOS = {
    "TPZVec": {
        "NElements": {"sigs": ["NElements() const"]},
        "resize": {"sigs": ["resize(const int64_t newsize)"]},
        "DebugStop": {"sigs": ["DebugStop"]},  # ruido do indice: nao e assinatura
    },
    "TPZManVector": {
        "Resize": {"sigs": ["Resize(const int64_t newsize, const T& object)", "Resize(const int64_t newsize)"]},
    },
}
HERANCA = {"TPZManVector": ["TPZVec"], "TPZVec": []}


class TestFerramentasDeConsulta(unittest.TestCase):
    def test_listar_metodos_inclui_herdados_com_o_dono(self):
        texto = consultas.listar_metodos("TPZManVector", METODOS, HERANCA)
        self.assertIn("Resize(const int64_t newsize, const T& object)", texto)
        self.assertIn("TPZVec::NElements() const", texto)
        self.assertNotIn("DebugStop", texto)

    def test_classe_inexistente_sugere_nomes_reais(self):
        texto = consultas.listar_metodos("TPZManVectr", METODOS, HERANCA)
        self.assertIn("does NOT exist", texto)
        self.assertIn("TPZManVector", texto)

    def test_assinatura_busca_na_base_e_nega_o_inventado(self):
        self.assertEqual(consultas.assinatura("TPZManVector", "resize", METODOS, HERANCA),
                         "TPZVec::resize(const int64_t newsize)")
        texto = consultas.assinatura("TPZManVector", "assign", METODOS, HERANCA)
        self.assertIn("TPZManVector::assign does NOT exist", texto)

    def test_buscar_card(self):
        from langchain_core.documents import Document

        class _Wiki:
            def similarity_search(self, query, k=5, filter=None):
                return [Document(page_content="# TPZVec card",
                                 metadata={"tipo": "doc_card", "source": f"classes/{query}.md"})]

        self.assertEqual(consultas.buscar_card("TPZVec", _Wiki()), "# TPZVec card")
        self.assertIn("Wiki unavailable", consultas.buscar_card("TPZVec", None))

    def test_flag_ligada_por_padrao(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertTrue(consultas.consulta_ativa())
            self.assertEqual(consultas.max_chamadas(), 6)
        with mock.patch.dict(os.environ, {"CONSULTA_FERRAMENTAS": "0"}):
            self.assertFalse(consultas.consulta_ativa())


class _Resp:
    def __init__(self, content="", tool_calls=None):
        self.content, self.tool_calls = content, tool_calls or []


class _LlmFalso:
    """Pede uma consulta por volta enquanto tiver ferramentas; sem elas responde."""

    def __init__(self):
        self.vistas = []

    def bind_tools(self, tools, tool_choice=None):
        llm = self

        class _Ligado:
            def invoke(self, msgs):
                llm.vistas.append(list(msgs))
                if tool_choice == "none":
                    return _Resp("final sem ferramentas")
                n = len([m for m in msgs if type(m).__name__ == "ToolMessage"])
                return _Resp(tool_calls=[{"name": "listar_metodos", "args": {"classe": "TPZVec"},
                                          "id": f"c{n}"}])
        return _Ligado()


class TestLacoDeConsultas(unittest.TestCase):
    def test_respeita_o_limite_de_chamadas_e_devolve_a_resposta_final(self):
        ferramentas = consultas.criar_ferramentas(METODOS, HERANCA, None)
        llm = _LlmFalso()
        resposta, chamadas = consultas.gerar_com_consultas(
            llm, [("system", "s"), ("human", "q")], ferramentas, 3, 999, log=lambda *_: None)
        self.assertEqual(resposta, "final sem ferramentas")
        self.assertEqual(len(chamadas), 3)
        ultimas = llm.vistas[-1]
        self.assertIn("NElements() const", ultimas[-2].content)  # resultado da ferramenta voltou
        self.assertIn("Lookup limit reached", ultimas[-1][1])


if __name__ == "__main__":
    unittest.main()
