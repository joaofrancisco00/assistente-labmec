import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "evals"))

import fila_revisao as fr  # noqa: E402
from pipeline.feedback import (  # noqa: E402
    id_resposta,
    registrar_comentario,
    registrar_voto,
    texto_do_like,
)

PROGRAMA = "Here it is:\n\n```cpp\nint main() { return 0; }\n```\nDone."


def _interacao(pergunta, resposta, comp="ok", exe="ok"):
    return {"quando": "2026-12-14T10:00:00", "pergunta": pergunta, "resposta": resposta,
            "compilacao": comp, "execucao": exe, "erros_semanticos": []}


class TestFeedback(unittest.TestCase):
    def test_voto_e_comentario_ligados_pelo_id(self):
        with tempfile.TemporaryDirectory() as d:
            arq = Path(d) / "feedback.jsonl"
            rid = registrar_voto(False, "resposta ruim", arq)
            self.assertEqual(rid, id_resposta("resposta ruim"))
            self.assertTrue(registrar_comentario(rid, "  SetFoo   nao existe ", arq))
            self.assertFalse(registrar_comentario(rid, "   ", arq))
            self.assertFalse(registrar_comentario("", "texto", arq))
            linhas = [json.loads(x) for x in arq.read_text(encoding="utf-8").splitlines()]
            self.assertEqual([r["tipo"] for r in linhas], ["voto", "comentario"])
            self.assertEqual(linhas[1]["comentario"], "SetFoo nao existe")

    def test_texto_do_like_aceita_formatos_do_gradio(self):
        self.assertEqual(texto_do_like("a"), "a")
        self.assertEqual(texto_do_like({"value": "b"}), "b")
        self.assertEqual(texto_do_like([{"text": "c"}, "d"]), "c\nd")


class TestFila(unittest.TestCase):
    def _votos(self, *votos):
        with tempfile.TemporaryDirectory() as d:
            arq = Path(d) / "f.jsonl"
            for gostou, resposta, comentario in votos:
                rid = registrar_voto(gostou, resposta, arq)
                if comentario:
                    registrar_comentario(rid, comentario, arq)
            return fr.ler_jsonl(arq)

    def test_separa_receita_e_teste(self):
        ui_bom = PROGRAMA + "\n\n---\n✅ validated"
        interacoes = [
            _interacao("write a Poisson program", PROGRAMA),
            _interacao("how do I set the conductivity?", "Use SetConductivity(k).", "nao_executada", "nao_executada"),
            _interacao("explain TPZGeoMesh", "It stores the mesh.", "nao_executada", "nao_executada"),
        ]
        feedback = self._votos(
            (True, ui_bom, None),
            (False, "Use SetConductivity(k).\n\n---\n⚠️", "SetConductivity does not exist"),
            (False, "It stores the mesh.", None),          # 👎 sem comentario: fica de fora
        )
        fila = fr.montar_fila(interacoes, feedback)
        tipos = {i["pergunta"]: i["tipo"] for i in fila}
        self.assertEqual(tipos, {"write a Poisson program": "receita",
                                 "how do I set the conductivity?": "teste"})
        self.assertTrue(all(i["status"] == "pendente" for i in fila))

    def test_receita_exige_compilar_rodar_e_gostar(self):
        interacoes = [_interacao("p", PROGRAMA, "ok", "crash")]
        feedback = self._votos((True, PROGRAMA, None))
        self.assertEqual(fr.montar_fila(interacoes, feedback), [])

    def test_anonimiza_e_deduplica(self):
        resp = "Error in C:\\Users\\fulano\\neopz\\main.cpp, ask fulano@lab.br"
        interacoes = [_interacao("Why does   it crash?", resp, "erros", "nao_executada"),
                      _interacao("why does it crash", resp + " again", "erros", "nao_executada")]
        feedback = self._votos((False, resp, "wrong header path /home/fulano/x.h"),
                               (False, resp + " again", "still wrong"))
        fila = fr.montar_fila(interacoes, feedback)
        self.assertEqual(len(fila), 1)
        item = fila[0]
        self.assertEqual(item["ocorrencias"], 2)
        texto = json.dumps(item, ensure_ascii=False)
        self.assertNotIn("fulano", texto)
        self.assertIn("<path>", texto)
        self.assertIn("<email>", texto)

    def test_decisao_e_promocao(self):
        with tempfile.TemporaryDirectory() as d:
            saida = Path(d)
            interacoes = [_interacao("how do I set the conductivity?", "Use SetK.", "nao_executada", "nao_executada")]
            feedback = self._votos((False, "Use SetK.", "SetK does not exist"))
            fila = fr.montar_fila(interacoes, feedback)
            item = fila[0]
            with self.assertRaises(ValueError):
                fr.promover(item, saida)          # ainda pendente
            fr.gravar_decisao(saida, item["id"], "aprovado")
            fila = fr.montar_fila(interacoes, feedback, fr.ler_decisoes(saida))
            res = fr.promover(fila[0], saida)
            caso = Path(res["arquivos"][0]).read_text(encoding="utf-8")
            self.assertIn("SetK does not exist", caso)
            self.assertTrue(str(res["arquivos"][0]).startswith(str(saida)))

    def test_rascunho_de_receita_fica_fora_da_wiki(self):
        item = {"id": "x", "tipo": "receita", "pergunta": "write a Poisson program",
                "resposta": PROGRAMA, "comentarios": [], "status": "aprovado"}
        cpp, md = fr.rascunho_receita(item)
        self.assertIn("int main()", cpp)
        self.assertIn(cpp, md)
        self.assertIn("DRAFT", md)

    def test_pagina_escapa_o_fechamento_de_script(self):
        fila = [{"id": "a", "tipo": "teste", "pergunta": "</script><b>", "resposta": "",
                 "comentarios": [], "compilacao": "", "execucao": "", "ocorrencias": 1,
                 "status": "pendente", "nota": ""}]
        pagina = fr.escrever_pagina(fila)
        self.assertNotIn("</script><b>", pagina)


if __name__ == "__main__":
    unittest.main()
