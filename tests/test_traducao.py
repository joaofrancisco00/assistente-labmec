"""Consulta da busca em inglês para perguntas em português (pipeline/traducao.py).

Rodar:  uv run python -m unittest tests.test_traducao -v
"""
import io
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline import traducao  # noqa: E402


class _LLM:
    def __init__(self, resposta=None, erro=None):
        self.resposta, self.erro, self.prompts = resposta, erro, []

    def invoke(self, prompt, **kw):
        self.prompts.append(prompt)
        if self.erro:
            raise self.erro
        return type("R", (), {"content": self.resposta})()


def _traduzir(pergunta, llm):
    with redirect_stdout(io.StringIO()):
        return traducao.consulta_para_busca(pergunta, llm)


class TestDeteccao(unittest.TestCase):
    def test_portugues(self):
        for q in ("como eu pego o valor da solucao num ponto?",
                  "pra um problema de conveccao-difusao qual matriz estrutural eu uso no neopz?",
                  "programa completo: Poisson no dominio em L com f = 1."):
            with self.subTest(q=q):
                self.assertTrue(traducao.parece_portugues(q))

    def test_ingles_com_palavras_ambiguas(self):
        # "do", "no", "a", "one" levavam a falso positivo no detector antigo
        for q in ("In a transient simulation I want one .vtk file per time step. How do I do it?",
                  "How do I use TPZMeshRefiner to do adaptive refinement?",
                  "This does not compile:\n\n```cpp\nauto *bc = mat->CreateBC(mat, 2, 0, val1, val2);\n```"):
            with self.subTest(q=q):
                self.assertFalse(traducao.parece_portugues(q))

    def test_codigo_nao_conta(self):
        self.assertFalse(traducao.parece_portugues("Why?\n```cpp\n// como fazer para que isso nao quebre\n```"))


class TestConsulta(unittest.TestCase):
    def test_ingles_nao_chama_o_llm(self):
        llm = _LLM("x")
        self.assertEqual(_traduzir("How do I set the order?", llm), ("How do I set the order?", False))
        self.assertEqual(llm.prompts, [])

    def test_traduz_e_preserva_o_codigo(self):
        pergunta = "isso nao compila, por que o `val2` da erro?\n```cpp\nauto *bc = f(val2);\n```"
        llm = _LLM("this does not compile, why does [[C1]] fail?\n[[C0]]")  # blocos primeiro
        consulta, ok = _traduzir(pergunta, llm)
        self.assertTrue(ok)
        self.assertEqual(consulta, "this does not compile, why does `val2` fail?\n```cpp\nauto *bc = f(val2);\n```")
        self.assertNotIn("auto *bc", llm.prompts[0])  # o código não vai para o tradutor

    def test_falha_do_llm_volta_ao_original(self):
        pergunta = "como eu mudo a ordem da malha?"
        self.assertEqual(_traduzir(pergunta, _LLM(erro=TimeoutError("x"))), (pergunta, False))

    def test_traducao_que_perde_o_codigo_e_descartada(self):
        pergunta = "por que `CreateBC` nao compila com essa matriz?"
        self.assertEqual(_traduzir(pergunta, _LLM("why does it not compile?")), (pergunta, False))

    def test_desligada_por_variavel(self):
        import os
        from unittest.mock import patch
        with patch.dict(os.environ, {"TRADUZIR_BUSCA": "0"}):
            self.assertEqual(_traduzir("como eu mudo a ordem da malha?", _LLM("x"))[1], False)


if __name__ == "__main__":
    unittest.main()
