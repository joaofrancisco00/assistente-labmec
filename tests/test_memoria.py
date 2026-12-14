import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline import memoria

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "evals"))
import fila_revisao  # noqa: E402

RESPOSTA = "Here it is.\n\n```cpp\n#include \"TPZGeoMesh.h\"\nint main() { TPZGeoMesh g; }\n```\n"


class _Reranker:
    """Nota alta quando as perguntas dividem palavras; registra os pares vistos."""

    def __init__(self):
        self.pares = []

    def predict(self, pares):
        self.pares += pares
        return [len(set(a.lower().split()) & set(b.lower().split())) for a, b in pares]


class _Wiki:
    def __init__(self, docs):
        self.docs = docs

    def similarity_search(self, query, k=4, filter=None):
        return [d for d in self.docs if not filter or d.metadata.get("tipo") == filter["tipo"]][:k]


class TestMemoria(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pasta = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_salvar_e_carregar_guarda_a_consulta_em_ingles(self):
        memoria.salvar_memoria("abc", "como crio uma malha 2D?", RESPOSTA,
                               consulta="how do I create a 2D mesh?", pasta=self.pasta)
        docs = memoria.carregar_documentos(self.pasta)
        self.assertEqual(len(docs), 1)
        self.assertEqual(docs[0].metadata["tipo"], memoria.TIPO_MEMORIA)
        self.assertEqual(docs[0].metadata["pergunta"], "how do I create a 2D mesh?")
        self.assertIn("TPZGeoMesh", docs[0].metadata["classes_usadas"])
        self.assertNotIn("<!--", docs[0].page_content)
        # mesmo id sobrescreve
        memoria.salvar_memoria("abc", "outra", RESPOSTA, pasta=self.pasta)
        self.assertEqual(len(memoria.carregar_documentos(self.pasta)), 1)

    def test_busca_compara_pergunta_com_pergunta_e_respeita_o_corte(self):
        memoria.salvar_memoria("a", "x", RESPOSTA, consulta="create a 2D mesh with quads", pasta=self.pasta)
        memoria.salvar_memoria("b", "y", RESPOSTA, consulta="solve darcy flow", pasta=self.pasta)
        wiki = _Wiki(memoria.carregar_documentos(self.pasta))
        rr = _Reranker()
        achados = memoria.buscar_memoria(wiki, "how to create a 2D mesh of quads", rr, min_score=3)
        self.assertEqual([Path(d.metadata["source"]).stem for d in achados], ["a"])
        self.assertTrue(all("```" not in b for _, b in rr.pares))  # nao compara com o codigo
        self.assertEqual(memoria.buscar_memoria(wiki, "unrelated question", rr, min_score=3), [])
        self.assertEqual(memoria.buscar_memoria(None, "x", rr), [])

    def test_flag(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertTrue(memoria.memoria_ativa())
        with mock.patch.dict(os.environ, {"MEMORIA_RESPOSTAS": "0"}):
            self.assertFalse(memoria.memoria_ativa())


class TestMemorizarDaFila(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pasta = Path(self.tmp.name)
        self.item = {"id": "r1", "tipo": "receita", "status": "aprovado",
                     "pergunta": "make a mesh", "consulta_busca": "make a mesh", "resposta": RESPOSTA}

    def tearDown(self):
        self.tmp.cleanup()

    def test_so_memoriza_aprovado_que_ainda_roda(self):
        r = fila_revisao.memorizar(self.item, self.pasta, verificar=lambda _: ("ok", []))
        self.assertTrue(r["memorizado"])
        self.assertTrue((self.pasta / "r1.md").exists())

        r = fila_revisao.memorizar(dict(self.item, id="r2"), self.pasta,
                                   verificar=lambda _: ("erro", ["boom"]))
        self.assertFalse(r["memorizado"])
        self.assertFalse((self.pasta / "r2.md").exists())

        with self.assertRaises(ValueError):
            fila_revisao.memorizar(dict(self.item, status="pendente"), self.pasta, verificar=lambda _: ("ok", []))
        with self.assertRaises(ValueError):
            fila_revisao.memorizar(dict(self.item, tipo="teste"), self.pasta, verificar=lambda _: ("ok", []))


if __name__ == "__main__":
    unittest.main()
