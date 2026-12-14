"""
Testes das funções puras de validação/correção do pipeline (sem LLM/Chroma).

Rodar:  python3 -m unittest discover -s tests -v
"""
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pipeline


class TestValidacaoDeIncludes(unittest.TestCase):
    WHITELIST = {"pzgmesh.h", "pzcmesh.h"}

    def test_stdlib_em_angulo_nao_e_alucinacao(self):
        # Regressão: <math.h> era validado contra a whitelist do NeoPZ e
        # marcado como header inexistente, disparando retries à toa
        codigo = '#include <math.h>\n#include <iostream>\n#include "pzgmesh.h"\n'
        self.assertEqual(pipeline._validar_includes(codigo, self.WHITELIST), {})

    def test_header_inventado_entre_aspas_e_flagado(self):
        problemas = pipeline._validar_includes('#include "pzfake.h"\n', self.WHITELIST)
        self.assertIn("pzfake.h", problemas)

    def test_presenca_conta_as_duas_formas(self):
        # Para PRESENÇA (correção automática), <...> e "..." contam ambos;
        # para VALIDAÇÃO, só "..."
        codigo = '#include <pzgmesh.h>\n#include "pzcmesh.h"\n'
        self.assertEqual(pipeline._extrair_includes(codigo),
                         ["pzgmesh.h", "pzcmesh.h"])
        self.assertEqual(pipeline._extrair_includes(codigo, apenas_aspas=True),
                         ["pzcmesh.h"])


class TestValidacaoDeIncludesPorClasse(unittest.TestCase):
    # Regressão do bug achado pela checagem de compilação (05/08/2026):
    # _validar_includes_por_classe comparava presença pelo BASENAME, então
    # "TPZMatPoisson.h" contava como igual a "Poisson/TPZMatPoisson.h" — a
    # forma sem prefixo de família passava validada e não compilava.
    # Atingia 187 das 847 classes do índice (Poisson, DarcyFlow, Elasticity,
    # Plasticity, Projection, ConsLaw, Electromagnetics, needrefactor).
    INDICE = {"TPZMatPoisson": "Material/Poisson/TPZMatPoisson.h",
              "TPZGeoMesh": "Mesh/pzgmesh.h"}

    def test_include_sem_prefixo_de_familia_e_flagado(self):
        codigo = '#include "TPZMatPoisson.h"\nTPZMatPoisson<> *m = nullptr;'
        problemas = pipeline._validar_includes_por_classe(codigo, self.INDICE, {})
        self.assertEqual(problemas, {"TPZMatPoisson": "Poisson/TPZMatPoisson.h"})

    def test_include_com_prefixo_de_familia_passa(self):
        codigo = '#include "Poisson/TPZMatPoisson.h"\nTPZMatPoisson<> *m = nullptr;'
        self.assertEqual(pipeline._validar_includes_por_classe(codigo, self.INDICE, {}), {})

    def test_classe_sem_prefixo_necessario_nao_e_afetada(self):
        # TPZGeoMesh não precisa de prefixo — basename continua a forma certa,
        # não pode virar falso positivo
        codigo = '#include "pzgmesh.h"\nTPZGeoMesh *g = nullptr;'
        self.assertEqual(pipeline._validar_includes_por_classe(codigo, self.INDICE, {}), {})


class TestCorrecaoAutomatica(unittest.TestCase):
    def test_classe_quase_certa_e_corrigida(self):
        # Regressão: TPZGeomMeshTools (inventado) repetido em 3 tentativas
        # mesmo com a sugestão certa no prompt
        codigo = "TPZGeomMeshTools::CreateGeoMeshOnGrid(2);"
        corrigido, correcoes = pipeline._corrigir_classes_automaticamente(
            codigo, {"TPZGeoMeshTools", "TPZGeoMesh"})
        self.assertIn("TPZGeoMeshTools::CreateGeoMeshOnGrid", corrigido)
        self.assertEqual(correcoes, ["TPZGeomMeshTools → TPZGeoMeshTools"])

    def test_metodo_sem_candidato_bom_nao_e_reescrito(self):
        # Regressão CreateRectMesh→CreateMesh: sem candidato de alta
        # confiança NA PRÓPRIA classe, a chamada fica intacta (continua
        # marcada como suspeita) em vez de ser trocada por engano
        codigo = "TPZGeoMeshTools::CreateRectMesh(2);"
        indice = {"TPZGeoMeshTools": ["CreateGeoMeshOnGrid", "CreateRefPattern"]}
        corrigido, correcoes = pipeline._corrigir_metodos_automaticamente(
            codigo, [("TPZGeoMeshTools", "CreateRectMesh")], indice)
        self.assertEqual(corrigido, codigo)
        self.assertEqual(correcoes, [])

    def test_metodo_quase_certo_e_corrigido(self):
        codigo = "gmesh->Prnt();"
        indice = {"TPZGeoMesh": ["Print", "NNodes"]}
        corrigido, correcoes = pipeline._corrigir_metodos_automaticamente(
            codigo, [("TPZGeoMesh", "Prnt")], indice)
        self.assertIn("gmesh->Print()", corrigido)
        self.assertEqual(correcoes, ["TPZGeoMesh::Prnt → TPZGeoMesh::Print"])

    def test_metodo_herdado_da_base_e_corrigido(self):
        codigo = "an.Soluton();\nint id = mat->GetId();"
        indice = {
            "TPZLinearAnalysis": ["Assemble"],
            "TPZAnalysis": ["Solution", "Solve"],
            "TPZMatPoisson": ["SetForcingFunction"],
            "TPZMaterial": ["Id", "Print"],
        }
        heranca = {
            "TPZLinearAnalysis": ["TPZAnalysis"],
            "TPZMatPoisson": ["TPZMaterial"],
        }
        corrigido, correcoes = pipeline._corrigir_metodos_automaticamente(
            codigo,
            [("TPZLinearAnalysis", "Soluton"), ("TPZMatPoisson", "GetId")],
            indice,
            heranca,
        )
        self.assertIn("an.Solution()", corrigido)
        self.assertIn("mat->Id()", corrigido)
        self.assertEqual(
            correcoes,
            [
                "TPZLinearAnalysis::Soluton → TPZLinearAnalysis::Solution",
                "TPZMatPoisson::GetId → TPZMatPoisson::Id",
            ],
        )

    def test_include_qualificado_para_material_da_api_nova(self):
        # Descoberto compilando as receitas: headers da API nova de materiais
        # ficam em subpastas (Material/Poisson/...) e o include precisa do
        # prefixo da família — o basename sozinho NÃO compila
        self.assertEqual(pipeline._include_para_header("Material/Poisson/TPZMatPoisson.h"),
                         "Poisson/TPZMatPoisson.h")
        self.assertEqual(pipeline._include_para_header("Material/DarcyFlow/TPZMixedDarcyFlow.h"),
                         "DarcyFlow/TPZMixedDarcyFlow.h")
        # Material raiz e demais diretórios de topo: basename continua certo
        self.assertEqual(pipeline._include_para_header("Material/TPZNullMaterial.h"),
                         "TPZNullMaterial.h")
        self.assertEqual(pipeline._include_para_header("Mesh/pzgmesh.h"), "pzgmesh.h")

    def test_injecao_usa_forma_compilavel(self):
        codigo = '```cpp\nint main() { TPZMatPoisson<STATE> *m = new TPZMatPoisson<STATE>(1, 2); }\n```\n'
        corrigido, correcoes = pipeline._corrigir_includes_automaticamente(
            codigo,
            {"TPZMatPoisson": "Material/Poisson/TPZMatPoisson.h"},
            {},
            {"TPZMatPoisson.h"},
        )
        self.assertIn('#include "Poisson/TPZMatPoisson.h"', corrigido)
        self.assertNotIn('#include "TPZMatPoisson.h"', corrigido)

    def test_injecao_cai_dentro_do_bloco_de_codigo(self):
        # Resposta SEM include nenhum: o header injetado ia para o topo do
        # texto, antes da cerca ```cpp. Ficava visível na prosa e — o que
        # importa — _extrair_blocos_codigo não o via, então o g++ compilava
        # sem include e acusava "não declarado" numa classe que existe
        resposta = ("Segue o material:\n\n```cpp\n"
                    "TPZMatPoisson<STATE> *m = new TPZMatPoisson<STATE>(1, 2);\n"
                    "```\n")
        corrigido, _ = pipeline._corrigir_includes_automaticamente(
            resposta,
            {"TPZMatPoisson": "Material/Poisson/TPZMatPoisson.h"},
            {},
            {"TPZMatPoisson.h"},
        )
        self.assertIn('#include "Poisson/TPZMatPoisson.h"',
                      pipeline._extrair_blocos_codigo(corrigido))
        self.assertNotIn("#include", corrigido.split("```")[0])

    def test_include_sem_prefixo_e_reescrito_no_lugar(self):
        # Regressão do bug de basename (ver TestValidacaoDeIncludesPorClasse):
        # quando o include ERRADO já está presente, a correção precisa
        # REESCREVER a linha, não só injetar uma segunda — duas linhas com o
        # mesmo basename ainda dariam "No such file or directory" na errada
        codigo = ('#include "TPZMatPoisson.h"\n'
                  'TPZMatPoisson<STATE> *m = new TPZMatPoisson<STATE>(1, 2);\n')
        corrigido, correcoes = pipeline._corrigir_includes_automaticamente(
            codigo,
            {"TPZMatPoisson": "Material/Poisson/TPZMatPoisson.h"},
            {},
            {"TPZMatPoisson.h"},
        )
        self.assertEqual(corrigido.count("#include"), 1)
        self.assertIn('#include "Poisson/TPZMatPoisson.h"', corrigido)
        self.assertEqual(correcoes,
                         ['TPZMatPoisson: #include "TPZMatPoisson.h" → "Poisson/TPZMatPoisson.h"'])

    def test_chute_estilo_pz_e_removido(self):
        # Regressão real (capturada pelo eval): ao explicar TPZInt1d o modelo
        # escrevia #include "pzint1d.h" — header inexistente, imitando a
        # convenção pzgmesh.h/pzquad.h. O certo é pzquad.h.
        codigo = '```cpp\n#include "pzint1d.h"\n\nTPZInt1d regra(2, 0);\n```\n'
        corrigido, correcoes = pipeline._corrigir_includes_automaticamente(
            codigo,
            {"TPZInt1d": "Integral/pzquad.h"},
            {},
            {"pzquad.h"},   # whitelist real: pzint1d.h NÃO existe
        )
        self.assertNotIn("pzint1d.h", corrigido)
        self.assertIn('#include "pzquad.h"', corrigido)

    def test_chute_nao_remove_header_que_existe(self):
        # Trava de segurança: se o include "chutado" for um header REAL,
        # ele não pode ser removido
        codigo = '#include "pzgmesh.h"\n\nTPZGeoMesh *g = new TPZGeoMesh();\n'
        corrigido, _ = pipeline._corrigir_includes_automaticamente(
            codigo, {"TPZGeoMesh": "Mesh/pzgmesh.h"}, {}, {"pzgmesh.h"})
        self.assertIn('#include "pzgmesh.h"', corrigido)

    def test_include_lixo_removido_e_certo_injetado(self):
        codigo = ('#include "pz.h"\n#include <iostream>\n\n'
                  'int main() { TPZGeoMesh *g = new TPZGeoMesh(); }\n')
        corrigido, correcoes = pipeline._corrigir_includes_automaticamente(
            codigo,
            {"TPZGeoMesh": "Mesh/pzgmesh.h"},
            {},
            {"pzgmesh.h"},
        )
        self.assertNotIn('"pz.h"', corrigido)
        self.assertIn('#include "pzgmesh.h"', corrigido)
        self.assertTrue(correcoes)


class TestRenomeacoes(unittest.TestCase):
    def test_renomeacao_conhecida_vence_o_difflib(self):
        # Regressão: difflib empurrou 'TPZMatLaplacian' (Poisson) para
        # 'TPZMatPlaca2' (material de placa) por semelhança de string.
        # Com o mapa curado, a renomeação vai direto para o destino certo.
        codigo = "TPZMatLaplacian *mat = new TPZMatLaplacian(1, 2);"
        whitelist = {"TPZMatPoisson", "TPZMatPlaca2", "TPZMat2dLin"}
        renames = {"TPZMatLaplacian": "TPZMatPoisson"}
        corrigido, correcoes = pipeline._corrigir_classes_automaticamente(
            codigo, whitelist, renames)
        self.assertIn("TPZMatPoisson", corrigido)
        self.assertNotIn("TPZMatLaplacian", corrigido)
        self.assertEqual(correcoes, ["TPZMatLaplacian → TPZMatPoisson [rename]"])

    def test_destino_fora_da_whitelist_nao_aplica(self):
        # Trava de segurança: entrada desatualizada no renames.json não pode
        # introduzir uma classe que não existe
        codigo = "TPZMatLaplacian *mat;"
        corrigido, correcoes = pipeline._corrigir_classes_automaticamente(
            codigo, {"TPZGeoMesh"}, {"TPZMatLaplacian": "TPZClasseQueNaoExiste"})
        self.assertIn("TPZMatLaplacian", corrigido)
        self.assertEqual(correcoes, [])

    def test_arquivo_renames_do_projeto_e_valido(self):
        # O renames.json versionado deve carregar e cada entrada deve fazer
        # sentido: a classe antiga foi removida (correção automática) OU só
        # existe no legado (dica no aviso "prefira a API atual"); o destino
        # sempre existe e não é ele próprio do legado.
        renames = pipeline._carregar_renames()
        self.assertIn("TPZMatLaplacian", renames)
        # Índice desta branch (banco_chroma_develop/) — não o da main
        if not pipeline.WHITELIST_FILE.exists():
            self.skipTest(f"{pipeline.WHITELIST_FILE} ausente — rode indexer.py")
        whitelist = set(
            pipeline.WHITELIST_FILE.read_text(encoding="utf-8").splitlines())
        legado = set(
            pipeline.LEGACY_CLASSES_FILE.read_text(encoding="utf-8").splitlines())
        for antiga, nova in renames.items():
            self.assertTrue(antiga not in whitelist or antiga in legado,
                            f"'{antiga}' existe na API atual — entrada desnecessária")
            self.assertIn(nova, whitelist,
                          f"'{nova}' não existe na whitelist — entrada inválida")
            self.assertNotIn(nova, legado,
                             f"'{nova}' é do legado — destino de rename deve ser da API atual")


class TestDespriorizacaoDeLegado(unittest.TestCase):
    def test_legado_vai_para_o_fim(self):
        from langchain_core.documents import Document
        docs = [
            Document(page_content="a", metadata={"source": "Material/needrefactor/REAL/mixedpoisson.h"}),
            Document(page_content="b", metadata={"source": "Material/Poisson/TPZMatPoisson.h"}),
            Document(page_content="c", metadata={"source": "PerfTests/progs/hybridmesh/pzhybridpoisson.h"}),
            Document(page_content="d", metadata={"source": "Mesh/pzcmesh.h"}),
        ]
        ordenados = pipeline._despriorizar_legado(docs)
        self.assertEqual([d.page_content for d in ordenados], ["b", "d", "a", "c"])

    def test_teste_e_benchmark_tambem_vao_para_o_fim(self):
        # UnitTest_PZ/Publications/PerfUtil compilam e são código vivo, mas o
        # CMake os monta com add_executable() — nunca entram na libpz. Como
        # exemplo de uso ensinariam a montar um teste unitário, não um problema
        # de FEM, e são 852 dos 5984 chunks da coleção de exemplos
        from langchain_core.documents import Document
        docs = [
            Document(page_content="a", metadata={"source": "UnitTest_PZ/TestDeRham/TPZMatDeRhamH1.cpp"}),
            Document(page_content="b", metadata={"source": "Material/Poisson/TPZMatPoisson.h"}),
            Document(page_content="c", metadata={"source": "Publications/hdiv3dpaper201504.h"}),
            Document(page_content="d", metadata={"source": "Mesh/pzcmesh.h"}),
        ]
        ordenados = pipeline._despriorizar_legado(docs)
        self.assertEqual([d.page_content for d in ordenados], ["b", "d", "a", "c"])

    def test_etiqueta_casa_por_componente_do_caminho(self):
        # A versão anterior casava por SUBSTRING: 'PerfUtil' dentro da string
        # marcaria como benchmark um 'Util/PerfUtilTimer.h', que é API real
        self.assertEqual(pipeline._fora_da_api("Util/PerfUtilTimer.h"), "")
        self.assertEqual(pipeline._fora_da_api("PerfUtil/pzcpudetect.h"), "teste/benchmark")
        self.assertEqual(pipeline._fora_da_api("Material/needrefactor/REAL/pzburger.h"), "legado")
        self.assertEqual(pipeline._fora_da_api("Mesh/pzcmesh.h"), "")


class TestLogDeInteracoes(unittest.TestCase):
    RESULTADO = {
        "resposta": "TPZGeoMesh *g = new TPZGeoMesh();",
        "valido": True,
        "tentativas": 1,
        "correcoes_automaticas": [],
        "alucinacoes": [],
        "includes": {},
        "includes_por_classe": {},
        "metodos_suspeitos": [("TPZGeoMesh", "Foo")],
        "classes_legado": ["TPZMatVelha"],
        "fontes": {"b.h", "a.h"},
    }

    def test_linhas_jsonl_validas_e_acumulativas(self):
        with tempfile.TemporaryDirectory() as tmp:
            caminho = Path(tmp) / "logs" / "interacoes.jsonl"
            pipeline._registrar_interacao("primeira pergunta", self.RESULTADO, caminho)
            pipeline._registrar_interacao("segunda pergunta", self.RESULTADO, caminho)
            linhas = caminho.read_text(encoding="utf-8").strip().splitlines()

        self.assertEqual(len(linhas), 2)
        registro = json.loads(linhas[0])
        self.assertEqual(registro["pergunta"], "primeira pergunta")
        self.assertTrue(registro["valido"])
        self.assertEqual(registro["metodos_suspeitos"], ["TPZGeoMesh::Foo"])
        self.assertEqual(registro["classes_legado"], ["TPZMatVelha"])
        self.assertEqual(registro["fontes"], ["a.h", "b.h"])

    def test_falha_de_log_nao_derruba_o_chat(self):
        # Caminho impossível (arquivo no lugar do diretório) — deve só avisar
        with tempfile.TemporaryDirectory() as tmp:
            bloqueio = Path(tmp) / "logs"
            bloqueio.write_text("sou um arquivo, não um diretório")
            caminho = bloqueio / "interacoes.jsonl"
            pipeline._registrar_interacao("pergunta", self.RESULTADO, caminho)  # não levanta


class MockDB:
    def __init__(self, docs_sim=None, docs_mmr=None):
        self.docs_sim = docs_sim or []
        self.docs_mmr = docs_mmr or []

    def similarity_search(self, query, k=1, filter=None):
        return self.docs_sim

    def max_marginal_relevance_search(self, query, k=4, fetch_k=8):
        return self.docs_mmr


class TestRecuperarContexto(unittest.TestCase):
    def test_fluxo_completo_ordena_corretamente(self):
        from langchain_core.documents import Document
        pergunta = "Como uso a TPZGeoMesh?"
        
        doc_header = Document(page_content="class TPZGeoMesh {};", metadata={"classe": "TPZGeoMesh", "source": "Mesh/pzgmesh.h"})
        doc_header_irrelevante = Document(page_content="class TPZOutra {};", metadata={"classe": "TPZOutra", "source": "Outra.h"})
        headers_db = MockDB(
            docs_sim=[doc_header],
            docs_mmr=[doc_header, doc_header_irrelevante]
        )

        doc_ex_bom = Document(page_content="TPZGeoMesh mesh;", metadata={"classes_usadas": "TPZGeoMesh", "source": "Examples/bom.cpp"})
        doc_ex_legado = Document(page_content="TPZGeoMesh mesh2;", metadata={"classes_usadas": "TPZGeoMesh", "source": "Material/needrefactor/velho.cpp"})
        examples_db = MockDB(docs_mmr=[doc_ex_legado, doc_ex_bom])

        doc_wiki_teoria = Document(page_content="A malha é...", metadata={"tipo": "conceito", "classes_usadas": "TPZGeoMesh", "source": "wiki.md"})
        doc_wiki_fluxo = Document(page_content="Tutorial enorme...", metadata={"tipo": "doc_fluxo", "classes_usadas": "TPZGeoMesh", "source": "tutorial.md"})
        wiki_db = MockDB(docs_mmr=[doc_wiki_fluxo, doc_wiki_teoria])

        class _RerankerPorConteudo:
            # o tutorial é pouco relevante para a pergunta (abaixo de
            # RECEITA_EXPLICATIVA_MIN); o resto pontua alto
            def predict(self, pairs):
                return [0.5 if "Tutorial" in doc else 10.0 for _, doc in pairs]

        with patch("pipeline.retrieval._get_reranker",
                   return_value=_RerankerPorConteudo()):
            h_docs, e_docs, w_docs, fontes = pipeline._recuperar_contexto(
                pergunta, headers_db, examples_db, wiki_db, explicativa=True
            )

        # Headers: garante dedup
        self.assertEqual(len(h_docs), 2)
        self.assertEqual(h_docs[0].metadata["classe"], "TPZGeoMesh")
        
        # Exemplos: legado desce pro fim
        self.assertEqual(len(e_docs), 2)
        self.assertEqual(e_docs[0].metadata["source"], "Examples/bom.cpp")
        self.assertEqual(e_docs[1].metadata["source"], "Material/needrefactor/velho.cpp")

        # Wiki: doc_fluxo fraco fica fora da pergunta explicativa
        self.assertEqual(len(w_docs), 1)
        self.assertEqual(w_docs[0].metadata["tipo"], "conceito")


class _RerankerFalso:
    """Devolve scores fixos na ordem dos pares recebidos — o que interessa é
    o corte por min_score, não o modelo."""
    def __init__(self, scores):
        self.scores = scores

    def predict(self, pairs):
        return self.scores


class TestRerankMinScore(unittest.TestCase):
    def _doc(self, nome, meta=None):
        from langchain_core.documents import Document
        m = {"source": f"{nome}.h"}
        m.update(meta or {})
        return Document(page_content=nome, metadata=m)

    def test_score_abaixo_do_minimo_e_descartado(self):
        docs = [self._doc("a"), self._doc("b"), self._doc("c")]
        with patch("pipeline.retrieval._get_reranker",
                   return_value=_RerankerFalso([5.0, -3.0, 2.0])):
            out = pipeline.retrieval._rerank_docs("pergunta", docs, top_k=3, min_score=-2.0)
        self.assertEqual([d.page_content for d in out], ["a", "c"])
        self.assertEqual(out[0].metadata["rerank_score"], 5.0)

    def test_sem_min_score_ordena_e_corta_no_top_k(self):
        docs = [self._doc("a"), self._doc("b"), self._doc("c")]
        with patch("pipeline.retrieval._get_reranker",
                   return_value=_RerankerFalso([5.0, -3.0, 2.0])):
            out = pipeline.retrieval._rerank_docs("pergunta", docs, top_k=2)
        self.assertEqual([d.page_content for d in out], ["a", "c"])

    def test_garantido_sobrevive_sem_passar_pelo_reranker(self):
        # garantidos entram via filter={"classe": ...} e nunca são reranqueados:
        # mesmo com o MMR devolvendo só lixo de score baixo, eles ficam
        garantido = self._doc("class TPZGeoMesh {};", {"classe": "TPZGeoMesh"})
        ruido = self._doc("header irrelevante")
        headers_db = MockDB(docs_sim=[garantido], docs_mmr=[ruido])
        vazio = MockDB()
        with patch("pipeline.retrieval._get_reranker",
                   return_value=_RerankerFalso([-9.0])):
            h_docs, e_docs, w_docs, _ = pipeline._recuperar_contexto(
                "TPZGeoMesh malha", headers_db, vazio, vazio)
        self.assertIn(garantido, h_docs)
        self.assertNotIn(ruido, h_docs)


class TestReservaDeVagasNaWiki(unittest.TestCase):
    def _doc(self, nome, tipo):
        from langchain_core.documents import Document
        return Document(page_content=nome, metadata={"tipo": tipo})

    def test_catalogo_entra_mesmo_perdendo_em_relevancia(self):
        # Regressão real: numa pergunta sobre Darcy em H1, as 3 vagas foram
        # ocupadas pelas receitas e o catálogo problema→material — único
        # documento que aponta TPZDarcyFlow — ficou de fora.
        pool = [self._doc("receita1", "doc_fluxo"),
                self._doc("receita2", "doc_fluxo"),
                self._doc("receita3", "doc_fluxo"),
                self._doc("catalogo", "doc_conceito")]
        escolhidos = [d.page_content for d in
                      pipeline._reservar_vagas_conceitos(pool, k=3, reservadas=1)]
        self.assertIn("catalogo", escolhidos)
        self.assertEqual(len(escolhidos), 3)

    def test_sem_conceito_disponivel_nao_perde_vaga(self):
        pool = [self._doc(f"receita{i}", "doc_fluxo") for i in range(4)]
        escolhidos = pipeline._reservar_vagas_conceitos(pool, k=3, reservadas=1)
        self.assertEqual(len(escolhidos), 3)

    def test_reserva_zero_preserva_ordem_original(self):
        pool = [self._doc("a", "doc_fluxo"), self._doc("b", "doc_conceito")]
        escolhidos = [d.page_content for d in
                      pipeline._reservar_vagas_conceitos(pool, k=2, reservadas=0)]
        self.assertEqual(escolhidos, ["a", "b"])

    def test_indexer_wiki_preenche_metadado_prioridade(self):
        import indexer_wiki
        self.assertEqual(
            indexer_wiki._prioridade(Path("wiki_neopz/wiki/flows/poisson2d-complete-recipe.md")),
            "alta",
        )
        docs = indexer_wiki._carregar_documentos()
        self.assertTrue(docs)
        self.assertTrue(all("prioridade" in d.metadata for d in docs))
        self.assertTrue(any(d.metadata.get("prioridade") == "alta" for d in docs))


class TestPerguntaExplicativa(unittest.TestCase):
    def test_explicativas(self):
        for p in ("O que é a classe TPZGeoMesh e para que ela serve?",
                  "Explique a classe TPZInt1d do NeoPZ",
                  "como funciona o AutoBuild?",
                  "qual a diferença entre TPZGeoMesh e TPZCompMesh?"):
            self.assertTrue(pipeline._pergunta_e_explicativa(p), p)

    def test_pedidos_de_codigo(self):
        for p in ("Crie uma malha geométrica 2D com TPZGeoMeshTools",
                  "Escreva um código completo de elasticidade",
                  "Explique como criar um código de Poisson",   # pede código
                  "resolva um problema de Darcy misto"):
            self.assertFalse(pipeline._pergunta_e_explicativa(p), p)

    def test_explicativas_em_ingles(self):
        for p in ("What is the TPZGeoMesh class and what is it for?",
                  "Explain the TPZInt1d class in NeoPZ",
                  "How does AutoBuild work?",
                  "What does AutoBuild do?",
                  "What's the difference between TPZGeoMesh and TPZCompMesh?"):
            self.assertTrue(pipeline._pergunta_e_explicativa(p), p)

    def test_pedidos_de_codigo_em_ingles(self):
        for p in ("Create a 2D geometric mesh with TPZGeoMeshTools",
                  "Write complete code for linear elasticity",
                  "Explain how to create a Poisson program",   # asks for code
                  "Solve a mixed Darcy problem"):
            self.assertFalse(pipeline._pergunta_e_explicativa(p), p)


class TestRegrasSemanticas(unittest.TestCase):
    MISTO = ('Here is the code:\n\n```cpp\n'
             '#include "DarcyFlow/TPZMixedDarcyFlow.h"\n'
             'auto *mat = new TPZMixedDarcyFlow(1, 2);\n'
             'cmesh->BuildMultiphysicsSpace(active, meshes);\n'
             '{solver}\n```\n')

    def test_solver_errado_no_misto_e_pego(self):
        r = pipeline.validar_semantica(self.MISTO.format(solver="solver.SetDirect(ECholesky);"))
        self.assertTrue(any("ELDLt" in e for e in r), r)

    def test_comentario_que_cita_o_solver_errado_nao_dispara(self):
        # Regressão real: a receita do Darcy misto tem o comentário
        # "saddle point: ELDLt, NEVER ECholesky"; o modelo o copiava junto e a
        # regra reprovava as 3 tentativas de um código correto
        codigo = self.MISTO.format(
            solver="// saddle point: ELDLt, NEVER ECholesky\nsolver.SetDirect(ELDLt);")
        self.assertEqual(pipeline.validar_semantica(codigo), [])

    def test_prosa_que_cita_o_solver_errado_nao_dispara(self):
        codigo = (self.MISTO.format(solver="solver.SetDirect(ELDLt);")
                  + "\nNote: ECholesky would fail here, because the system is indefinite.")
        self.assertEqual(pipeline.validar_semantica(codigo), [])


class TestRegrasElasticidade3D(unittest.TestCase):
    ELAST3D = ('```cpp\n'
               '#include "Elasticity/TPZElasticity3D.h"\n'
               '// in 3D it is TPZElasticity3D — the 2D class is ONLY for 2D\n'
               'TPZManVector<STATE, 3> force = {0., 0., -1.};\n'
               'auto *mat = new TPZElasticity3D(1, E, nu, force);\n'
               '```\n')

    def test_comentario_sobre_o_material_2d_nao_dispara(self):
        # Regressão real do benchmark elasticidade_3d: o comentário citava a
        # classe 2D e planeStress; o auto-include adicionava o header dela e a
        # regra do construtor 2D reprovava as 3 tentativas de um código correto
        self.assertEqual(pipeline.validar_semantica(self.ELAST3D), [])

    def test_construtor_2d_transplantado_para_3d_e_pego(self):
        codigo = ('```cpp\n'
                  '#include "Elasticity/TPZElasticity3D.h"\n'
                  'constexpr int planeStress{1};\n'
                  'auto *mat = new TPZElasticity3D(id, E, nu, planeStress);\n'
                  '```\n')
        r = pipeline.validar_semantica(codigo)
        self.assertTrue(any("TPZElasticity3D" in e for e in r), r)


class TestHistoricoDeConversa(unittest.TestCase):
    def test_vazio_nao_adiciona_nada(self):
        self.assertEqual(pipeline._formatar_historico([]), "")
        self.assertEqual(pipeline._formatar_historico(None), "")

    def test_limita_trocas_e_trunca_respostas(self):
        historico = [(f"pergunta {i}", "x" * 5000) for i in range(5)]
        texto = pipeline._formatar_historico(historico, max_trocas=3, max_chars_resposta=100)
        # só as 3 últimas trocas entram
        self.assertNotIn("pergunta 0", texto)
        self.assertNotIn("pergunta 1", texto)
        self.assertIn("pergunta 2", texto)
        self.assertIn("pergunta 4", texto)
        # respostas longas são truncadas
        self.assertIn("[... answer truncated ...]", texto)
        self.assertNotIn("x" * 200, texto)

    def test_historico_entra_no_prompt(self):
        prompt = pipeline._montar_prompt(
            "e como refino essa malha?", "CONTEXTO", "sistema", set(), set(),
            historico=[("como crio uma malha?", "Use TPZGeoMeshTools.")],
        )
        self.assertIn("CONVERSATION HISTORY", prompt)
        self.assertIn("como crio uma malha?", prompt)
        # a tarefa atual continua sendo a pergunta nova
        self.assertIn("Task: e como refino essa malha?", prompt)

    def test_followup_preserva_classes_da_resposta_anterior_na_busca(self):
        consultas = []

        def _fake_rec(consulta, *a, **kw):
            consultas.append(consulta)
            return [], [], [], set()

        llm = _LLMFalso("Resposta textual de seguimento.")
        with patch.object(pipeline, "_recuperar_contexto", side_effect=_fake_rec), \
             redirect_stdout(io.StringIO()):
            pipeline.gerar_codigo(
                "Now change it to order 3",
                llm=llm,
                headers_db=MockDB(),
                examples_db=MockDB(),
                whitelist={"TPZDarcyFlow"},
                headers_whitelist=set(),
                system_base="sistema",
                historico=[("solve darcy", "```cpp\nTPZDarcyFlow *m = new TPZDarcyFlow(1, 2);\n```")],
            )
        self.assertEqual(len(consultas), 1)
        self.assertIn("TPZDarcyFlow", consultas[0])
        self.assertIn("Now change it to order 3", consultas[0])


class TestDeteccaoDeCodigo(unittest.TestCase):
    def test_prosa_nao_e_codigo(self):
        prosa = ("A classe TPZGeoMesh representa a malha geométrica do NeoPZ. "
                 "Ela armazena os nós e elementos da geometria do problema.")
        self.assertFalse(pipeline._resposta_contem_codigo(prosa))

    def test_codigo_e_detectado(self):
        self.assertTrue(pipeline._resposta_contem_codigo("```cpp\nint main() {}\n```"))
        self.assertTrue(pipeline._resposta_contem_codigo(
            "TPZGeoMesh *gmesh = new TPZGeoMesh();"))


class _DBFalso:
    """Banco vetorial que não devolve nada — o que interessa nestes testes é o
    LOOP (validação → compilação → retry), não a recuperação."""
    def max_marginal_relevance_search(self, *a, **kw):
        return []

    def similarity_search(self, *a, **kw):
        return []


class _LLMFalso:
    """Devolve respostas pré-programadas, uma por tentativa (repete a última se
    acabarem), e guarda os prompts recebidos para inspeção."""
    def __init__(self, *respostas):
        self.respostas = list(respostas)
        self.prompts = []

    def stream(self, prompt):
        self.prompts.append(prompt)
        yield self.respostas[min(len(self.prompts) - 1, len(self.respostas) - 1)]


class TestCompilacaoNoLoop(unittest.TestCase):
    """
    A compilação plugada em gerar_codigo — a confirmação POR CLASSE que a
    whitelist global de métodos não dá.

    Cenário-base (real, de tests/test_compilacao.py): SetElasticity existe no
    NeoPZ — em TPZElasticity2D. Chamado num TPZDarcyFlow, passa por todas as
    checagens de NOME e ia embora carimbado "✅ Nomes verificados". Aqui
    `_compilar_codigo` é dublê: o loop é o objeto do teste, não o g++ (a
    compilação de verdade tem cobertura em tests/test_compilacao.py e exige
    NeoPZ instalado).
    """
    RESPOSTA_QUE_NAO_COMPILA = (
        "Segue o material de Darcy:\n\n```cpp\n"
        '#include "DarcyFlow/TPZDarcyFlow.h"\n'
        "TPZDarcyFlow *mat = new TPZDarcyFlow(1, 2);\n"
        "mat->SetElasticity(2.e3, 0.3);\n```\n"
    )
    RESPOSTA_COM_CLASSE_INVENTADA = (
        "Agora vai:\n\n```cpp\n"
        '#include "DarcyFlow/TPZDarcyFlow.h"\n'
        "TPZCoisaQueNaoExiste *mat = nullptr;\n```\n"
    )
    ERRO_GPP = ["'class TPZDarcyFlow' has no member named 'SetElasticity'"]

    def _gerar(self, llm):
        """gerar_codigo com o mínimo para o loop rodar. methods_whitelist
        contém SetElasticity de propósito: é o ponto do teste que a validação
        de nomes APROVA a chamada."""
        db = _DBFalso()
        with redirect_stdout(io.StringIO()), \
             patch.object(pipeline, "validar_semantica", return_value=[]):
            return pipeline.gerar_codigo(
                "material de darcy",
                llm=llm, headers_db=db, examples_db=db,
                whitelist={"TPZDarcyFlow"},
                headers_whitelist={"TPZDarcyFlow.h"},
                system_base="sistema",
                methods_whitelist={"SetElasticity"},
            )

    def test_nomes_aprovam_o_que_o_compilador_reprova(self):
        llm = _LLMFalso(self.RESPOSTA_QUE_NAO_COMPILA)
        with patch.object(pipeline, "_compilar_codigo",
                          return_value={"status": "erros", "erros": self.ERRO_GPP, "ignorados": 0}):
            r = self._gerar(llm)
        # A validação de nomes não achou nada — era exatamente assim que o
        # selo saía em cima de código que não compila
        self.assertEqual(r["alucinacoes"], [])
        self.assertEqual(r["metodos_suspeitos"], [])
        # ...e agora o resultado NÃO é válido, com o erro do compilador junto
        self.assertFalse(r["valido"])
        self.assertEqual(r["compilacao"]["erros"], self.ERRO_GPP)
        # 2ª tentativa dá diagnóstico idêntico → parada antecipada aborta o retry
        self.assertEqual(r["tentativas"], 2)

    def test_erro_do_compilador_volta_no_prompt_do_retry(self):
        llm = _LLMFalso(self.RESPOSTA_QUE_NAO_COMPILA)
        with patch.object(pipeline, "_compilar_codigo",
                          return_value={"status": "erros", "erros": self.ERRO_GPP, "ignorados": 0}):
            self._gerar(llm)
        self.assertNotIn("COMPILER", llm.prompts[0])       # 1ª tentativa: nada a corrigir
        self.assertIn("COMPILER", llm.prompts[1])
        self.assertIn("has no member named 'SetElasticity'", llm.prompts[1])

    def test_erro_de_aridade_volta_no_prompt_do_retry(self):
        # Regressão real do benchmark refinamento_uniforme: a chamada com
        # aridade errada reprovava a resposta (via v["erros_aridade"]) mas o
        # prompt do retry nunca mencionava o erro — gerar_codigo não passava
        # erros_aridade ao _montar_prompt, e o modelo repetiu
        # UniformRefinement(1, gmesh) nas 3 tentativas.
        errada = ("```cpp\nTPZDarcyFlow *mat = new TPZDarcyFlow(1, 2);\n"
                  "mat->SetConstantPermeability(1.0, 2.0);\n```\n")
        certa = ("```cpp\nTPZDarcyFlow *mat = new TPZDarcyFlow(1, 2);\n"
                 "mat->SetConstantPermeability(1.0);\n```\n")
        llm = _LLMFalso(errada, certa)
        db = _DBFalso()
        with redirect_stdout(io.StringIO()), \
             patch.object(pipeline, "validar_semantica", return_value=[]), \
             patch.object(pipeline, "_compilar_codigo",
                          return_value={"status": "ok", "erros": [], "ignorados": 0}):
            r = pipeline.gerar_codigo(
                "material de darcy",
                llm=llm, headers_db=db, examples_db=db,
                whitelist={"TPZDarcyFlow"},
                headers_whitelist={"TPZDarcyFlow.h"},
                system_base="sistema",
                methods_whitelist={"SetConstantPermeability"},
                class_methods_index={"TPZDarcyFlow": {
                    "SetConstantPermeability": {"min_args": 1, "max_args": 1}}},
            )
        self.assertNotIn("ARITY ERROR", llm.prompts[0])   # 1ª tentativa: nada a corrigir
        self.assertIn("ARITY ERROR", llm.prompts[1])
        self.assertIn("SetConstantPermeability", llm.prompts[1])
        self.assertTrue(r["valido"])
        self.assertEqual(r["tentativas"], 2)
        self.assertTrue(r["diagnosticos"][0]["erros_aridade"])
        self.assertIn("SetConstantPermeability", r["diagnosticos"][0]["erros_aridade"][0])

    def test_erro_de_aridade_de_construtor_entra_no_resultado(self):
        # Caso real do benchmark: TPZManVector<REAL,3> v(1., 2., 3.) — o
        # construtor mora no índice sob o nome da própria classe, e a
        # verificação tem de reprovar a resposta SEM precisar do g++
        resposta = ("Segue:\n\n```cpp\nTPZManVector<REAL,3> v(1., 2., 3.);\n```\n")
        with redirect_stdout(io.StringIO()), \
             patch.object(pipeline, "validar_semantica", return_value=[]):
            v = pipeline._verificar_resposta(
                resposta,
                whitelist={"TPZManVector"},
                headers_whitelist=set(),
                methods_whitelist={"Print"},
                class_header_index={},
                class_methods_index={"TPZManVector": {"TPZManVector": {
                    "min_args": 0, "max_args": 2,
                    "sigs": ["TPZManVector(const int64_t size = 0)",
                             "TPZManVector(const int64_t size, const T& copy)"]}}},
                collisions={}, renames={}, legacy_classes=set(),
                destinos={"TPZManVector"},
            )
        self.assertEqual(len(v["erros_aridade"]), 1)
        self.assertIn("TPZManVector::TPZManVector", v["erros_aridade"][0])
        self.assertIn("got 3", v["erros_aridade"][0])
        self.assertFalse(v["nomes_ok"])
        self.assertFalse(v["valido"])

    def test_compilacao_ok_vira_selo_mais_forte(self):
        llm = _LLMFalso(self.RESPOSTA_QUE_NAO_COMPILA)
        with patch.object(pipeline, "_compilar_codigo",
                          return_value={"status": "ok", "erros": [], "ignorados": 0}):
            r = self._gerar(llm)
        self.assertTrue(r["valido"])
        self.assertEqual(r["compilacao"]["status"], "ok")
        self.assertEqual(r["tentativas"], 1)

    def test_sem_neopz_instalado_nada_muda(self):
        # O caso de quem instalou pelo Caminho A do README: sem compilador, a
        # checagem some em silêncio. Se este teste falhar, plugar a compilação
        # virou REGRESSÃO para a maioria dos usuários.
        for status in ("indisponivel", "inconclusivo", "timeout"):
            with self.subTest(status=status):
                llm = _LLMFalso(self.RESPOSTA_QUE_NAO_COMPILA)
                with patch.object(pipeline, "_compilar_codigo",
                                  return_value={"status": status, "erros": [], "ignorados": 2}):
                    r = self._gerar(llm)
                self.assertTrue(r["valido"])
                self.assertEqual(r["tentativas"], 1)

    def test_prosa_nao_e_compilada(self):
        llm = _LLMFalso("A classe TPZDarcyFlow representa o escoamento em meio poroso.")
        with patch.object(pipeline, "_compilar_codigo") as compilar:
            r = self._gerar(llm)
        compilar.assert_not_called()
        self.assertTrue(r["valido"])

    def test_retry_pior_nao_apaga_a_melhor_tentativa(self):
        # A regressão que plugar a compilação poderia criar: antes, a tentativa
        # com nomes limpos era devolvida na hora; agora ela vira insumo de
        # retry. Se as seguintes alucinarem, é ELA que tem de voltar.
        llm = _LLMFalso(self.RESPOSTA_QUE_NAO_COMPILA, self.RESPOSTA_COM_CLASSE_INVENTADA)
        with patch.object(pipeline, "_compilar_codigo",
                          return_value={"status": "erros", "erros": self.ERRO_GPP, "ignorados": 0}):
            r = self._gerar(llm)
        self.assertIn("TPZDarcyFlow", r["resposta"])
        self.assertNotIn("TPZCoisaQueNaoExiste", r["resposta"])
        self.assertEqual(r["alucinacoes"], [])
        self.assertEqual(r["compilacao"]["erros"], self.ERRO_GPP)


class TestClasseForaDaInstalacao(unittest.TestCase):
    """
    Classe que EXISTE no NeoPZ mas cujo header a instalação não tem.

    O índice classe→header é montado a partir da pasta do CÓDIGO-FONTE; a
    compilação roda contra a BIBLIOTECA INSTALADA. 238 das 847 classes do
    índice estão numa e não na outra, e o pipeline tratava a diferença como
    culpa do modelo: injetava o include certo-no-source, o g++ respondia
    "No such file or directory", _erro_denuncia_alucinacao lia isso como
    alucinação — dois retries queimados e resposta sem selo, por uma classe
    que existe de verdade.
    """
    BURGER = {"TPZBurger": "Material/needrefactor/REAL/pzburger.h"}
    CODIGO = "int main() { TPZBurger *m = new TPZBurger(1, 2); }\n"

    def setUp(self):
        pipeline.validation._INDISPONIVEL_CACHE.clear()
        self.maxDiff = None

    tearDown = setUp

    def test_dir_fora_do_build_dispensa_instalacao(self):
        # needrefactor/ não é citado em nenhum CMakeLists do NeoPZ (develop e
        # 2022): é fato da revisão, não da máquina — vale mesmo sem NeoPZ
        # instalado, que é o Caminho A do README
        with patch.object(pipeline.validation, "_neopz_prefix", return_value=None):
            self.assertEqual(pipeline._motivo_indisponivel(self.BURGER["TPZBurger"]),
                             "not part of the NeoPZ build")
            self.assertIsNone(pipeline._motivo_indisponivel("Mesh/pzgmesh.h"))

    def test_sonda_responde_pela_instalacao_desta_maquina(self):
        # Plasticidade é opção de build (BUILD_PLASTICITY_MATERIALS): as MESMAS
        # classes existem na instalação de quem ligou a flag e faltam na de quem
        # não ligou. Por isso a resposta vem de sondar a instalação — uma lista
        # gravada no repo mentiria em metade das máquinas.
        caminho = "Material/Plasticity/TPZMatElastoPlastic.h"
        with tempfile.TemporaryDirectory() as tmp:
            inc = Path(tmp) / "include" / "Material"
            (inc / "Plasticity").mkdir(parents=True)
            with patch.object(pipeline.validation, "_neopz_prefix", return_value=Path(tmp)), \
                 patch.object(pipeline.validation, "_include_flags", return_value=[f"-I{inc}"]):
                self.assertEqual(pipeline._motivo_indisponivel(caminho),
                                 "não está nesta instalação do NeoPZ")
                pipeline.validation._INDISPONIVEL_CACHE.clear()
                (inc / "Plasticity" / "TPZMatElastoPlastic.h").write_text("")
                self.assertIsNone(pipeline._motivo_indisponivel(caminho))

    def test_include_impossivel_nao_e_injetado(self):
        with patch.object(pipeline.validation, "_neopz_prefix", return_value=None):
            corrigido, correcoes = pipeline._corrigir_includes_automaticamente(
                self.CODIGO, self.BURGER, {}, {"pzburger.h"})
        self.assertNotIn("#include", corrigido)
        self.assertEqual(correcoes, [])

    def test_include_impossivel_nao_e_exigido(self):
        # Exigir dispararia retry a cada tentativa, sem nunca poder ser atendido
        with patch.object(pipeline.validation, "_neopz_prefix", return_value=None):
            self.assertEqual(
                pipeline._validar_includes_por_classe(self.CODIGO, self.BURGER, {}), {})

    def test_classe_inutilizavel_nao_e_destino_de_correcao(self):
        # A whitelist responde "existe no NeoPZ" e por isso mantém TPZBurger —
        # mas ela também é a lista de DESTINOS da correção determinística, e o
        # chute 'TPZBurguer' era reescrito para uma classe que não compila em
        # máquina nenhuma, com selo de "corrigido automaticamente" junto
        codigo = "int main() { TPZBurguer *m = nullptr; }"
        whitelist = {"TPZBurger", "TPZDarcyFlow"}
        with patch.object(pipeline.validation, "_neopz_prefix", return_value=None):
            destinos = pipeline._whitelist_utilizavel(whitelist, self.BURGER)
            _, correcoes = pipeline._corrigir_classes_automaticamente(
                codigo, whitelist, {}, destinos=destinos)
        self.assertNotIn("TPZBurger", destinos)
        self.assertIn("TPZDarcyFlow", destinos)   # classe utilizável fica
        self.assertEqual(correcoes, [])           # sem destino, nome fica alucinado

    def test_classe_fora_do_indice_continua_sendo_destino(self):
        # Não saber onde a classe mora não é motivo para descartá-la: sem
        # entrada no índice classe→header, ela segue disponível como destino
        with patch.object(pipeline.validation, "_neopz_prefix", return_value=None):
            destinos = pipeline._whitelist_utilizavel({"TPZClasseNova"}, self.BURGER)
        self.assertEqual(destinos, {"TPZClasseNova"})

    def test_loop_nao_acusa_alucinacao_nem_queima_retry(self):
        llm = _LLMFalso("Segue:\n\n```cpp\nTPZBurger *mat = new TPZBurger(1, 2);\n```\n")
        db = _DBFalso()
        with patch.object(pipeline.validation, "_neopz_prefix", return_value=None), \
             patch.object(pipeline, "_compilar_codigo") as compilar, \
             redirect_stdout(io.StringIO()):
            r = pipeline.gerar_codigo(
                "equação de convecção",
                llm=llm, headers_db=db, examples_db=db,
                whitelist={"TPZBurger"},
                headers_whitelist={"pzburger.h"},
                system_base="sistema",
                class_header_index=self.BURGER,
            )
        # Sem o header, o g++ cospe "was not declared in this scope" para cada
        # uso — diagnóstico que também está em _DIAG_ALUCINACAO. Compilar aqui
        # só geraria acusação falsa em cascata.
        compilar.assert_not_called()
        self.assertEqual(r["compilacao"]["status"], "indisponivel")
        self.assertEqual(r["tentativas"], 1)          # antes: MAX_RETRIES + 1
        self.assertTrue(r["valido"])
        self.assertEqual(r["alucinacoes"], [])
        self.assertEqual(r["classes_indisponiveis"],
                         {"TPZBurger": "not part of the NeoPZ build"})


class TestClassesCitadasEmErros(unittest.TestCase):
    def test_classe_do_diagnostico_vira_reforco(self):
        erros = ["'class TPZDarcyFlow' has no member named 'SetElasticity'"]
        self.assertEqual(
            pipeline._classes_citadas_em_erros(erros, {"TPZDarcyFlow", "TPZGeoMesh"}),
            {"TPZDarcyFlow"})

    def test_ruido_de_template_fora_da_whitelist_e_descartado(self):
        # g++ despeja tipos instanciados na mensagem; buscar chunk de nome que
        # não existe na whitelist só poluiria o contexto do retry
        erros = ["no matching function for call to 'TPZVecInexistente<double>::Resize()'"]
        self.assertEqual(pipeline._classes_citadas_em_erros(erros, {"TPZDarcyFlow"}), set())


class TestReforcoPorNomeCitadoEmErro(unittest.TestCase):
    ERRO_ENUM = ["'EHexa' is not a member of 'MMeshType'"]
    DECL_ENUM = "enum class MMeshType\n{\n    ETriangular, EQuadrilateral, EHexahedral\n};"

    class _DBComHeaders(_DBFalso):
        def __init__(self, docs):
            from langchain_core.documents import Document
            self.docs = [Document(page_content=t, metadata={"source": f, "classe": ""})
                         for f, t in docs]
            self.consultas = []

        def similarity_search(self, consulta, k=4, **kw):
            self.consultas.append(consulta)
            return self.docs[:k]

    def test_nomes_fora_do_padrao_tpz_saem_do_erro(self):
        nomes = pipeline._nomes_citados_em_erros(
            self.ERRO_ENUM + ["'class TPZVec<int>' has no member named 'Push'"])
        self.assertIn("MMeshType", nomes)
        self.assertIn("EHexa", nomes)
        self.assertNotIn("TPZVec", nomes)

    def test_so_entra_doc_que_declara_o_nome(self):
        db = self._DBComHeaders([("Pre/uso.h", "void f(MMeshType t);"),
                                 ("Pre/MMeshType.h", self.DECL_ENUM)])
        docs = pipeline._buscar_declaracoes_por_nome(db, {"MMeshType", "EHexa"}, limite=2)
        self.assertEqual([d.metadata["source"] for d in docs], ["Pre/MMeshType.h"])

    def test_declaracao_do_enum_chega_ao_prompt_do_retry(self):
        llm = _LLMFalso("```cpp\nint main() { auto t = MMeshType::EHexa; return 0; }\n```\n")
        db = self._DBComHeaders([("Pre/MMeshType.h", self.DECL_ENUM)])
        with patch.object(pipeline, "_compilar_codigo",
                          return_value={"status": "erros", "erros": self.ERRO_ENUM, "ignorados": 0}), \
             patch.object(pipeline, "validar_semantica", return_value=[]), \
             patch.object(pipeline.time, "sleep"), \
             redirect_stdout(io.StringIO()):
            pipeline.gerar_codigo("3D mesh", llm=llm, headers_db=db, examples_db=_DBFalso(),
                                  whitelist={"TPZGeoMesh"}, headers_whitelist=set(),
                                  system_base="sistema")
        self.assertNotIn("EHexahedral", llm.prompts[0])
        self.assertIn("EHexahedral", llm.prompts[1])


class TestCardsGarantidos(unittest.TestCase):
    """Os cards de API (tipo 'doc_card') perdiam o rerank da wiki para
    páginas de prosa e nunca entravam no contexto. Quando a pergunta cita a
    classe pelo nome, o card é garantido no início de w_docs — fora do
    K_WIKI, como `garantidos` faz com headers."""

    def _contexto(self, pergunta, wiki_db):
        headers_db = MockDB()
        examples_db = MockDB()
        with patch("pipeline.retrieval._get_reranker",
                   return_value=_RerankerFalso([10.0] * 20)):
            return pipeline._recuperar_contexto(
                pergunta, headers_db, examples_db, wiki_db, explicativa=True)

    def _card(self, classe):
        from langchain_core.documents import Document
        return Document(
            page_content=f"# {classe} — API card",
            metadata={"tipo": "doc_card", "classes_usadas": classe,
                      "source": f"wiki/classes/{classe}.md"})

    def test_card_entra_quando_a_pergunta_cita_a_classe(self):
        card = self._card("TPZCondensedCompEl")
        prosa = Document_wiki("conceito", "condensacao.md")
        wiki_db = MockDB(docs_sim=[card], docs_mmr=[prosa])
        _, _, w_docs, _ = self._contexto(
            "How does TPZCondensedCompEl work?", wiki_db)
        self.assertEqual(w_docs[0].metadata["tipo"], "doc_card")
        self.assertIn("TPZCondensedCompEl", w_docs[0].page_content)

    def test_card_nao_entra_sem_classe_citada(self):
        # Pergunta sem nome de classe nem palavra do mapa de intenção:
        # nada aponta TPZCondensedCompEl, então o card é filtrado
        card = self._card("TPZCondensedCompEl")
        prosa = Document_wiki("conceito", "condensacao.md")
        wiki_db = MockDB(docs_sim=[card], docs_mmr=[prosa])
        _, _, w_docs, _ = self._contexto(
            "What is the computational mesh?", wiki_db)
        self.assertNotIn("doc_card", {d.metadata.get("tipo") for d in w_docs})

    def test_card_nao_conta_no_k_wiki(self):
        from pipeline.config import K_WIKI
        card = self._card("TPZCondensedCompEl")
        prosas = [Document_wiki("conceito", f"prosa{i}.md") for i in range(K_WIKI)]
        wiki_db = MockDB(docs_sim=[card], docs_mmr=prosas)
        _, _, w_docs, _ = self._contexto(
            "How does TPZCondensedCompEl work?", wiki_db)
        self.assertEqual(len(w_docs), K_WIKI + 1)
        self.assertEqual(w_docs[0].metadata["tipo"], "doc_card")

    def test_falso_positivo_de_similaridade_e_filtrado(self):
        # similarity_search pode devolver o card de OUTRA classe — só é
        # aceito se a classe citada constar em classes_usadas do card
        card_outra = self._card("TPZCompMeshTools")
        wiki_db = MockDB(docs_sim=[card_outra], docs_mmr=[])
        _, _, w_docs, _ = self._contexto(
            "How does TPZCondensedCompEl work?", wiki_db)
        self.assertEqual(w_docs, [])


def Document_wiki(tipo, source):
    from langchain_core.documents import Document
    return Document(page_content=f"prosa {source}",
                    metadata={"tipo": tipo, "classes_usadas": "", "source": source})


def _gerar(pergunta, llm):
    return pipeline.gerar_codigo(
        pergunta,
        llm=llm,
        headers_db=MockDB(),
        examples_db=MockDB(),
        wiki_db=None,
        whitelist={"TPZGeoMesh"},
        headers_whitelist={"pzgmesh.h"},
        methods_whitelist=set(),
        class_header_index={},
        class_methods_index={},
        collisions={},
        renames={},
        legacy_classes=set(),
        enum_values_index={},
        system_base="system",
    )


_CODIGO_INVALIDO = "```cpp\nTPZClasseQueNaoExiste *x = nullptr;\n```"


class TestRetryPorEdicao(unittest.TestCase):
    def test_segunda_tentativa_recebe_o_codigo_anterior(self):
        llm = _LLMFalso(_CODIGO_INVALIDO, "Resposta final sem código.")
        resultado = _gerar("solve a problem", llm)
        self.assertEqual(resultado["tentativas"], 2)
        self.assertIn(_CODIGO_INVALIDO, llm.prompts[1])
        self.assertIn("fix ONLY the flagged parts", llm.prompts[1])
        self.assertNotIn("YOUR PREVIOUS CODE", llm.prompts[0])


class TestParadaAntecipada(unittest.TestCase):
    def test_diagnostico_identico_aborta_o_retry(self):
        llm = _LLMFalso(_CODIGO_INVALIDO)
        resultado = _gerar("solve a problem", llm)
        self.assertEqual(resultado["tentativas"], 2)
        self.assertEqual(len(resultado["diagnosticos"]), 2)


class TestClassesPorIntencao(unittest.TestCase):
    def test_vtk_sugere_class_sem_citar_nome(self):
        classes = pipeline.retrieval._classes_por_intencao(
            "export the solution to vtk")
        self.assertIn("TPZVTKGenerator", classes)

    def test_radicas_casam_palavras_derivadas(self):
        # O \b no fim do padrão impedia "condens" de casar "condensation" —
        # os radicais do mapa nunca disparavam
        classes = pipeline.retrieval._classes_por_intencao(
            "using static condensation")
        self.assertIn("TPZCompMeshTools", classes)

    def test_refinamento_deriva(self):
        for pergunta in ("refines it uniformly twice", "refining the mesh"):
            with self.subTest(pergunta=pergunta):
                self.assertIn("TPZCheckGeom",
                              pipeline.retrieval._classes_por_intencao(pergunta))

    def test_elastostatics_deriva_de_elast(self):
        self.assertIn("TPZElasticity2D", pipeline.retrieval._classes_por_intencao(
            "plane elastostatics"))


class TestClassesDefinidasNaResposta(unittest.TestCase):
    """Classes TPZ* que a própria resposta define com corpo:
    (A) redeclaração de classe real → erro semântico;
    (B) derivada de base real, não citada na pergunta → classe do usuário;
    (C) fachada sem base real (ou citada na pergunta) → alucinação."""
    WL = {"TPZBndCondT", "TPZMatPoisson", "TPZGeoMesh"}

    def _verificar(self, resposta, pergunta="use a boundary condition", **kw):
        with patch.object(pipeline, "_compilar_codigo",
                          return_value={"status": "inconclusivo",
                                        "erros": [], "ignorados": 1}), \
             redirect_stdout(io.StringIO()):
            return pipeline._verificar_resposta(
                resposta,
                whitelist=self.WL,
                headers_whitelist=set(),
                methods_whitelist=kw.get("methods_whitelist", set()),
                class_header_index={},
                class_methods_index=kw.get("class_methods_index", {}),
                collisions={}, renames={}, legacy_classes=set(),
                destinos=self.WL,
                inheritance_index=kw.get("inheritance_index", {}),
                pergunta=pergunta,
            )

    def test_derivada_de_base_real_e_classe_do_usuario(self):
        resposta = ("```cpp\n"
                    "class TPZMinhaBC : public TPZBndCondT<STATE> {\n"
                    "public:\n    void Foo(int a) {}\n"
                    "};\n"
                    "TPZMinhaBC bc(1);\nbc.Foo(1);\n```\n")
        v = self._verificar(resposta, methods_whitelist={"Print"})
        self.assertNotIn("TPZMinhaBC", v["alucinacoes"])
        self.assertEqual(v["metodos_suspeitos"], [])
        self.assertEqual(v["classes_usuario"], {"TPZMinhaBC": ["TPZBndCondT"]})

    def test_metodo_fora_do_corpo_da_classe_do_usuario_flaga(self):
        # Foo está no corpo e passa; Inventado não está no corpo, nem nas
        # bases, nem na whitelist global — continua suspeito
        resposta = ("```cpp\n"
                    "class TPZMinhaBC : public TPZBndCondT<STATE> {\n"
                    "public:\n    void Foo(int a) {}\n"
                    "};\n"
                    "TPZMinhaBC bc(1);\nbc.Inventado();\n```\n")
        v = self._verificar(resposta, methods_whitelist={"Print"})
        self.assertIn(("TPZMinhaBC", "Inventado"), v["metodos_suspeitos"])

    def test_classe_do_usuario_nao_e_reescrita_pela_correcao(self):
        # TPZMatPoisson2 é próximo de TPZMatPoisson por string — sem a lista
        # de ignorar, a correção automática reescreveria o nome da classe
        resposta = ("```cpp\n"
                    "class TPZMatPoisson2 : public TPZMatPoisson<STATE> {\n"
                    "public:\n    void Foo(int a) {}\n"
                    "};\n```\n")
        v = self._verificar(resposta)
        self.assertIn("TPZMatPoisson2", v["resposta"])
        self.assertEqual(v["correcoes_automaticas"], [])
        self.assertEqual(v["classes_usuario"], {"TPZMatPoisson2": ["TPZMatPoisson"]})

    def test_fachada_sem_base_real_continua_alucinacao(self):
        resposta = ("```cpp\n"
                    "class TPZNavierStokes {\n"
                    "public:\n    void SetViscosity(double v) {}\n"
                    "};\n```\n")
        v = self._verificar(resposta)
        self.assertIn("TPZNavierStokes", v["alucinacoes"])

    def test_derivada_citada_na_pergunta_continua_alucinacao(self):
        # Citada na pergunta como se fosse NeoPZ, ela não é "classe do
        # usuário" — segue a regra de hoje
        resposta = ("```cpp\n"
                    "class TPZDirichletXY : public TPZBndCondT<STATE> {\n"
                    "public:\n    void Foo(int a) {}\n"
                    "};\n```\n")
        v = self._verificar(resposta,
                            pergunta="how does TPZDirichletXY work in NeoPZ?")
        self.assertIn("TPZDirichletXY", v["alucinacoes"])

    def test_redeclaracao_de_classe_real_vira_erro_semantico(self):
        v = self._verificar("```cpp\nclass TPZGeoMesh { };\n```\n")
        self.assertTrue(any("TPZGeoMesh is a real NeoPZ class" in e
                            for e in v["erros_semanticos"]), v["erros_semanticos"])
        self.assertNotIn("TPZGeoMesh", v["alucinacoes"])
        self.assertFalse(v["nomes_ok"])

    def test_redeclaracao_em_pergunta_explicativa_e_ignorada(self):
        # "What is TPZGeoMesh?" pode colar a declaração real da classe como
        # ilustração — não é pedido de código, não é redeclaração
        codigo = ("```cpp\nclass TPZGeoMesh : public TPZSavable {\n"
                  "public:\n    int Dimension() const;\n};\n```\n")
        v = self._verificar(codigo, pergunta="What is the TPZGeoMesh class?")
        self.assertEqual(v["erros_semanticos"], [])
        v = self._verificar(codigo,
                            pergunta="Write code that creates a TPZGeoMesh")
        self.assertTrue(any("TPZGeoMesh is a real NeoPZ class" in e
                            for e in v["erros_semanticos"]), v["erros_semanticos"])


class TestSleepSoParaAPI(unittest.TestCase):
    def test_ollama_nao_dorme_entre_retries(self):
        OllamaLLMFalso = type("OllamaLLM", (_LLMFalso,), {})
        llm = OllamaLLMFalso(_CODIGO_INVALIDO)
        with patch("pipeline.time.sleep") as dormir:
            _gerar("solve a problem", llm)
        dormir.assert_not_called()


class TestPrefixCacheETelemetria(unittest.TestCase):
    def test_prefixo_estatico_identico_entre_tentativas(self):
        from langchain_core.documents import Document
        contexto = "=== HEADERS ===\nclass TPZGeoMesh {};\n"
        extra = Document(page_content="class TPZDarcyFlow {};",
                         metadata={"source": "TPZDarcyFlow.h", "classe": "TPZDarcyFlow"})
        p1 = pipeline.prompt._montar_prompt(
            "solve Darcy", contexto, "SYS", {"TPZGeoMesh"}, {"pzgmesh.h"},
            classes_contexto={"TPZGeoMesh"})
        p2 = pipeline.prompt._montar_prompt(
            "solve Darcy", contexto, "SYS", {"TPZGeoMesh"}, {"pzgmesh.h"},
            classes_contexto={"TPZGeoMesh"},
            classes_alucinadas=["TPZFake"],
            erros_aridade=["TPZManVector::TPZManVector expects 1 arg, got 3."],
            resposta_anterior="```cpp\nTPZFake x;\n```",
            extras_docs=[extra],
        )
        marcador = "\n\nTask: solve Darcy"
        idx = p1.index(marcador)
        self.assertEqual(p1[:idx], p2[:idx])
        self.assertIn("initializer list", p2)
        self.assertIn("ADDITIONAL DECLARATIONS (for retry)", p2)

    def test_diagnostico_registra_tempos_por_etapa(self):
        llm = _LLMFalso("Resposta apenas textual.")
        r = _gerar("what is TPZGeoMesh?", llm)
        self.assertEqual(len(r["diagnosticos"]), 1)
        tempos = r["diagnosticos"][0].get("tempos", {})
        for chave in ("recuperacao_s", "llm_s", "validacao_s", "compilacao_s", "execucao_s"):
            self.assertIn(chave, tempos)

    def test_classe_inexistente_na_pergunta_avisada_na_primeira_tentativa(self):
        llm = _LLMFalso("That requested class does not exist in NeoPZ; consider TPZGeoMesh instead.")
        _gerar("How do I use TPZNavierStokes for cavity flow?", llm)
        self.assertEqual(len(llm.prompts), 1)
        self.assertIn("NON-EXISTENT CLASSES MENTIONED IN THE QUESTION", llm.prompts[0])
        self.assertIn("TPZNavierStokes", llm.prompts[0])
        self.assertNotIn("Rewrite the code using the correct names.", llm.prompts[0])

    def test_fallback_api_nao_sobrescreve_ctx_llm(self):
        class _LLMFalha429:
            def stream(self, prompt):
                raise RuntimeError("429 Resource Exhausted")

        ctx = pipeline.PipelineContext(
            llm=_LLMFalha429(), headers_db=MockDB(), examples_db=MockDB(), wiki_db=None,
            whitelist={"TPZGeoMesh"}, headers_whitelist={"pzgmesh.h"},
            methods_whitelist=set(), class_header_index={}, class_methods_index={},
            collisions={}, renames={}, legacy_classes=set(), system_base="system",
        )
        llm_original = ctx.llm
        fallback_llm = _LLMFalso("Resposta local.")
        with patch.object(pipeline, "ChatOllama", return_value=fallback_llm), \
             redirect_stdout(io.StringIO()):
            r = pipeline.gerar_codigo("What is TPZGeoMesh?", ctx)
        self.assertEqual(r["resposta"], "Resposta local.")
        self.assertIs(ctx.llm, llm_original)


class TestChatOllamaERoteamentoHibrido(unittest.TestCase):
    def test_chat_ollama_recebe_mensagens_system_e_human_sem_dormir(self):
        ChatOllamaFalso = type("ChatOllama", (_LLMFalso,), {})
        llm = ChatOllamaFalso(_CODIGO_INVALIDO, "Resposta final sem código.")
        with patch("pipeline.time.sleep") as dormir, redirect_stdout(io.StringIO()):
            r = _gerar("solve a problem", llm)
        dormir.assert_not_called()
        self.assertEqual(r["tentativas"], 2)
        self.assertIsInstance(llm.prompts[0], list)
        self.assertEqual(llm.prompts[0][0], ("system", "system"))
        self.assertEqual(llm.prompts[0][1][0], "human")
        self.assertIn("Task: solve a problem", llm.prompts[0][1][1])

    def test_roteamento_hibrido_usa_local_na_t1_e_escalona_para_gemini_na_t2(self):
        from langchain_core.documents import Document

        GeminiFalso = type("ChatGoogleGenerativeAI", (_LLMFalso,), {})
        LocalFalso = type("ChatOllama", (_LLMFalso,), {})
        gemini = GeminiFalso("Resposta final do Gemini.")
        local = LocalFalso(_CODIGO_INVALIDO)
        receita = Document(
            page_content="# Flow recipe",
            metadata={"tipo": "doc_fluxo", "rerank_score": 4.5, "source": "wiki/flows/p.md"},
        )
        with patch.object(pipeline, "_criar_llm_local", return_value=local), \
             patch.object(pipeline, "_recuperar_contexto", return_value=([], [], [receita], set())), \
             patch("pipeline.time.sleep"), \
             redirect_stdout(io.StringIO()):
            r = pipeline.gerar_codigo(
                "Solve 2D Poisson",
                llm=gemini, headers_db=MockDB(), examples_db=MockDB(),
                whitelist={"TPZGeoMesh"}, headers_whitelist={"pzgmesh.h"},
                system_base="system",
            )
        self.assertEqual(len(local.prompts), 1)
        self.assertEqual(len(gemini.prompts), 1)
        self.assertEqual(r["resposta"], "Resposta final do Gemini.")
        self.assertEqual(r["tentativas"], 2)

    def test_roteamento_hibrido_vai_direto_ao_gemini_sem_receita_forte(self):
        GeminiFalso = type("ChatGoogleGenerativeAI", (_LLMFalso,), {})
        LocalFalso = type("ChatOllama", (_LLMFalso,), {})
        gemini = GeminiFalso("Resposta direta do Gemini.")
        local = LocalFalso("Resposta local.")
        with patch.object(pipeline, "_criar_llm_local", return_value=local), \
             patch.object(pipeline, "_recuperar_contexto", return_value=([], [], [], set())), \
             redirect_stdout(io.StringIO()):
            r = pipeline.gerar_codigo(
                "Write complete code for 1D Poisson",
                llm=gemini, headers_db=MockDB(), examples_db=MockDB(),
                whitelist={"TPZGeoMesh"}, headers_whitelist={"pzgmesh.h"},
                system_base="system",
            )
        self.assertEqual(local.prompts, [])
        self.assertEqual(len(gemini.prompts), 1)
        self.assertEqual(r["resposta"], "Resposta direta do Gemini.")

    def test_roteamento_hibrido_cai_para_gemini_se_ollama_estiver_offline(self):
        class _LocalOffline:
            def stream(self, payload):
                raise ConnectionError("Ollama offline")

        GeminiFalso = type("ChatGoogleGenerativeAI", (_LLMFalso,), {})
        gemini = GeminiFalso("Resposta via Gemini fallback.")
        with patch.object(pipeline, "_criar_llm_local", return_value=_LocalOffline()), \
             patch.object(pipeline, "_recuperar_contexto", return_value=([], [], [], set())), \
             redirect_stdout(io.StringIO()):
            r = pipeline.gerar_codigo(
                "What is TPZGeoMesh?",
                llm=gemini, headers_db=MockDB(), examples_db=MockDB(),
                whitelist={"TPZGeoMesh"}, headers_whitelist={"pzgmesh.h"},
                system_base="system",
            )
        self.assertEqual(r["resposta"], "Resposta via Gemini fallback.")
        self.assertEqual(len(gemini.prompts), 1)

    def test_roteamento_hibrido_desligado_por_env_var(self):
        import os

        GeminiFalso = type("ChatGoogleGenerativeAI", (_LLMFalso,), {})
        LocalFalso = type("ChatOllama", (_LLMFalso,), {})
        gemini = GeminiFalso("Resposta 100% Gemini.")
        local = LocalFalso("Local nao chamado.")
        with patch.dict(os.environ, {"ROTEAMENTO_HIBRIDO": "0"}), \
             patch.object(pipeline, "_criar_llm_local", return_value=local), \
             patch.object(pipeline, "_recuperar_contexto", return_value=([], [], [], set())), \
             redirect_stdout(io.StringIO()):
            r = pipeline.gerar_codigo(
                "What is TPZGeoMesh?",
                llm=gemini, headers_db=MockDB(), examples_db=MockDB(),
                whitelist={"TPZGeoMesh"}, headers_whitelist={"pzgmesh.h"},
                system_base="system",
            )
        self.assertEqual(local.prompts, [])
        self.assertEqual(r["resposta"], "Resposta 100% Gemini.")


class TestCorrecaoCaseIncludeEPadroesAPI(unittest.TestCase):
    def test_include_case_insensitive_corrigido(self):
        resp = '```cpp\n#include "tpzcompelhdivduplconnects.h"\n```\n'
        novo, corr = pipeline.correction._corrigir_includes_automaticamente(
            resp, {}, {}, headers_whitelist={"TPZCompElHDivDuplConnects.h"})
        self.assertIn('#include "TPZCompElHDivDuplConnects.h"', novo)
        self.assertTrue(any("TPZCompElHDivDuplConnects.h" in c for c in corr))

    def test_corrigir_padroes_conhecidos(self):
        resp = (
            "```cpp\n"
            "TPZAutoPointer<TPZGeoMesh> gmesh = TPZGeoMesh();\n"
            "gmesh->CreateGeoElement(pztopology::TPZTriangle::ClassId(), nodes, 1, -1);\n"
            "TPZVTKGenerator vtk(cmesh, {\"Solution\"}, \"out\", 0);\n"
            "vtk.SetSolution(sol);\n"
            "```\n"
        )
        novo, corr = pipeline.correction._corrigir_padroes_conhecidos(resp)
        self.assertIn("new TPZGeoMesh()", novo)
        self.assertIn("ETriangle", novo)
        self.assertNotIn("TPZTriangle::ClassId()", novo)
        self.assertIn("int64_t elIndex = -1;", novo)
        self.assertNotIn("SetSolution", novo)
        self.assertGreaterEqual(len(corr), 3)


class TestIntencoesNovasEPodaExemplos(unittest.TestCase):
    def test_novos_gatilhos_de_intencao(self):
        self.assertIn(
            "TPZCompElHDiv",
            pipeline.retrieval._classes_por_intencao("Compare H1 and H(div) spaces"),
        )
        self.assertIn(
            "TPZDarcyFlow",
            pipeline.retrieval._classes_por_intencao("Write a 2D H1 Darcy program"),
        )
        self.assertIn(
            "TPZGeoMesh",
            pipeline.retrieval._classes_por_intencao("Write a snippet that adds four nodes"),
        )
        self.assertIn(
            "TPZMatPoisson",
            pipeline.retrieval._classes_por_intencao("Solve a Poisson problem"),
        )
        self.assertIn(
            "TPZCompElHCurl",
            pipeline.retrieval._classes_por_intencao("Create an H(curl) space"),
        )
        self.assertIn(
            "TPZLinearAnalysis",
            pipeline.retrieval._classes_por_intencao("Compute the L2 error with exact solution"),
        )
        self.assertIn(
            "TPZInterpolationSpace",
            pipeline.retrieval._classes_por_intencao("Apply p-refinement to the mesh"),
        )
        self.assertIn(
            "TPZBndCondT",
            pipeline.retrieval._classes_por_intencao("Set a Dirichlet boundary condition"),
        )

    def test_poda_exemplos_quando_receita_forte_presente(self):
        from langchain_core.documents import Document
        receita = Document(
            page_content="# Flow recipe",
            metadata={"tipo": "doc_fluxo", "classes_usadas": "TPZDarcyFlow", "source": "wiki/flows/darcy.md"},
        )
        exemplos = [
            Document(page_content=f"ex {i}", metadata={"tipo": "exemplo", "source": f"ex{i}.cpp"})
            for i in range(3)
        ]
        headers_db = MockDB()
        examples_db = MockDB(docs_mmr=exemplos)
        wiki_db = MockDB(docs_mmr=[receita])
        with patch("pipeline.retrieval._get_reranker",
                   return_value=_RerankerFalso([5.0] * 10)), \
             redirect_stdout(io.StringIO()):
            _, e_docs, w_docs, _ = pipeline._recuperar_contexto(
                "Write a 2D H1 Darcy program", headers_db, examples_db, wiki_db, explicativa=False)
        self.assertTrue(any(d.metadata.get("tipo") == "doc_fluxo" for d in w_docs))
        self.assertEqual(len(e_docs), 1)

    def test_dedup_header_com_card_e_teto_de_uma_receita_forte(self):
        from langchain_core.documents import Document

        header_cmesh = Document(
            page_content="class TPZCompMesh {};",
            metadata={"classe": "TPZCompMesh", "source": "Mesh/pzcmesh.h"},
        )
        header_outro = Document(
            page_content="class TPZLinearAnalysis {};",
            metadata={"classe": "TPZLinearAnalysis", "source": "Analysis/TPZLinearAnalysis.h"},
        )
        card_cmesh = Document(
            page_content="# TPZCompMesh — API card",
            metadata={"tipo": "doc_card", "classes_usadas": "TPZCompMesh",
                      "source": "wiki_neopz/wiki/classes/TPZCompMesh.md"},
        )
        card_falso_positivo = Document(
            page_content="# TPZCompMeshTools — API card",
            metadata={"tipo": "doc_card", "classes_usadas": "TPZCompMesh, TPZCompMeshTools",
                      "source": "wiki_neopz/wiki/classes/TPZCompMeshTools.md"},
        )
        receita1 = Document(
            page_content="# Elasticity 2D recipe",
            metadata={"tipo": "doc_fluxo", "classes_usadas": "TPZElasticity2D",
                      "source": "wiki/flows/elasticity2d.md"},
        )
        receita2 = Document(
            page_content="# Poisson 2D recipe",
            metadata={"tipo": "doc_fluxo", "classes_usadas": "TPZMatPoisson",
                      "source": "wiki/flows/poisson2d.md"},
        )
        conceito = Document(
            page_content="# Material catalog",
            metadata={"tipo": "doc_conceito", "classes_usadas": "TPZElasticity2D",
                      "source": "wiki/concepts/catalog.md"},
        )
        exemplos = [
            Document(page_content=f"ex {i}", metadata={"tipo": "exemplo", "source": f"ex{i}.cpp"})
            for i in range(3)
        ]

        headers_db = MockDB(docs_sim=[header_cmesh], docs_mmr=[header_cmesh, header_outro])
        examples_db = MockDB(docs_mmr=exemplos)
        wiki_db = MockDB(
            docs_sim=[card_falso_positivo, card_cmesh],
            docs_mmr=[receita1, receita2, conceito],
        )

        # Scores: headers=[4.0, 3.0], exemplos=[2.0, 1.5, 1.2], wiki=[5.4, 3.3, 1.0]
        class _RerankerSeq:
            def __init__(self):
                self.chamadas = 0

            def predict(self, pairs):
                self.chamadas += 1
                if self.chamadas == 1:
                    return [4.0, 3.0][:len(pairs)]
                if self.chamadas == 2:
                    return [2.0, 1.5, 1.2][:len(pairs)]
                return [5.4, 3.3, 1.0][:len(pairs)]

        with patch("pipeline.retrieval._get_reranker", return_value=_RerankerSeq()), \
             redirect_stdout(io.StringIO()):
            h_docs, e_docs, w_docs, _ = pipeline._recuperar_contexto(
                "Use TPZCompMesh to solve 2D elasticity",
                headers_db, examples_db, wiki_db, explicativa=False,
            )

        # Card de TPZCompMesh entrou, falso positivo TPZCompMeshTools foi descartado
        cards = [d for d in w_docs if d.metadata.get("tipo") == "doc_card"]
        self.assertEqual([Path(d.metadata["source"]).stem for d in cards], ["TPZCompMesh"])
        # Header duplicado de TPZCompMesh foi removido de h_docs, mantendo o outro header
        self.assertEqual([d.metadata.get("classe") for d in h_docs], ["TPZLinearAnalysis"])
        # Apenas a receita mais forte (elasticity2d, 5.4 vs 3.3) ficou em w_docs
        receitas = [d for d in w_docs if d.metadata.get("tipo") == "doc_fluxo"]
        self.assertEqual([d.metadata["source"] for d in receitas], ["wiki/flows/elasticity2d.md"])
        # Exemplos podados para 1 quando há receita forte
        self.assertEqual(len(e_docs), 1)

    def test_mantem_segunda_receita_quando_ha_empate_tecnico(self):
        from langchain_core.documents import Document

        receita1 = Document(
            page_content="# Manual geomesh recipe",
            metadata={"tipo": "doc_fluxo", "classes_usadas": "TPZGeoMesh",
                      "source": "wiki/flows/manual.md"},
        )
        receita2 = Document(
            page_content="# Poisson 2D recipe",
            metadata={"tipo": "doc_fluxo", "classes_usadas": "TPZMatPoisson",
                      "source": "wiki/flows/poisson2d.md"},
        )
        conceito = Document(
            page_content="# Concept",
            metadata={"tipo": "doc_conceito", "classes_usadas": "",
                      "source": "wiki/concepts/c.md"},
        )
        wiki_db = MockDB(docs_mmr=[receita1, receita2, conceito])
        with patch("pipeline.retrieval._get_reranker",
                   return_value=_RerankerFalso([4.96, 4.72, 1.0])), \
             redirect_stdout(io.StringIO()):
            _, _, w_docs, _ = pipeline._recuperar_contexto(
                "Create a 2D mesh and solve Poisson",
                MockDB(), MockDB(), wiki_db, explicativa=False,
            )
        receitas = {d.metadata["source"] for d in w_docs if d.metadata.get("tipo") == "doc_fluxo"}
        self.assertEqual(receitas, {"wiki/flows/manual.md", "wiki/flows/poisson2d.md"})


class TestProvedoresNvidiaEOpenAICompativel(unittest.TestCase):
    def test_obter_llm_usa_nvidia_nim_quando_chave_definida(self):
        import os

        env_limpo = {
            k: v for k, v in os.environ.items()
            if k not in ("LLM_API_KEY", "NVIDIA_API_KEY", "NVIDIA_MODEL", "NVIDIA_BASE_URL",
                         "NVIDIA_THINKING", "GOOGLE_API_KEY", "USAR_LOCAL")
        }
        env_limpo["NVIDIA_API_KEY"] = "nvapi-teste"
        capturado = {}

        def _fake_chat_openai(**kwargs):
            capturado.update(kwargs)
            return _LLMFalso("ok")

        with patch.dict(os.environ, env_limpo, clear=True), \
             patch.object(pipeline, "ChatOpenAI", side_effect=_fake_chat_openai), \
             redirect_stdout(io.StringIO()):
            pipeline.obter_llm()
        self.assertEqual(capturado["api_key"], "nvapi-teste")
        self.assertEqual(capturado["base_url"], pipeline.NVIDIA_BASE_URL)
        self.assertEqual(capturado["model"], "nvidia/nemotron-3.5-super-vl-120b-a12b")
        self.assertEqual(capturado["max_retries"], 0)
        self.assertEqual(
            capturado["extra_body"],
            {"chat_template_kwargs": {"enable_thinking": False}},
        )

    def test_obter_llm_com_modelo_preciso_troca_so_o_modelo(self):
        import os

        capturado = {}

        def _fake_chat_openai(**kwargs):
            capturado.update(kwargs)
            return _LLMFalso("ok")

        with patch.dict(os.environ, {"NVIDIA_API_KEY": "nvapi-teste"}, clear=True), \
             patch.object(pipeline, "ChatOpenAI", side_effect=_fake_chat_openai), \
             redirect_stdout(io.StringIO()):
            pipeline.obter_llm("moonshotai/kimi-k3.1-pro")
        self.assertEqual(capturado["model"], "moonshotai/kimi-k3.1-pro")
        self.assertEqual(capturado["api_key"], "nvapi-teste")
        self.assertNotIn("extra_body", capturado)  # enable_thinking é só do nemotron

    def test_modelo_preciso_disponivel_so_com_chave_nvidia(self):
        import os

        casos = [
            ({"NVIDIA_API_KEY": "nvapi-teste"}, True),
            ({}, False),
            ({"NVIDIA_API_KEY": "nvapi-teste", "USAR_LOCAL": "1"}, False),
            ({"NVIDIA_API_KEY": "nvapi-teste", "LLM_API_KEY": "sk-x"}, False),
        ]
        for env, esperado in casos:
            with self.subTest(env=env), patch.dict(os.environ, env, clear=True):
                self.assertEqual(pipeline.modelo_preciso_disponivel(), esperado)

    def test_obter_llm_nvidia_com_thinking_ligado_omite_enable_thinking_false(self):
        import os

        env_limpo = {
            "NVIDIA_API_KEY": "nvapi-teste",
            "NVIDIA_THINKING": "1",
        }
        capturado = {}

        def _fake_chat_openai(**kwargs):
            capturado.update(kwargs)
            return _LLMFalso("ok")

        with patch.dict(os.environ, env_limpo, clear=True), \
             patch.object(pipeline, "ChatOpenAI", side_effect=_fake_chat_openai), \
             redirect_stdout(io.StringIO()):
            pipeline.obter_llm()
        self.assertNotIn("extra_body", capturado)

    def test_obter_llm_usa_api_generica_openai_compativel(self):
        import os

        env_limpo = {
            "LLM_API_KEY": "sk-deepseek",
            "LLM_BASE_URL": "https://api.deepseek.com",
            "LLM_MODEL": "deepseek-flash",
            "NVIDIA_API_KEY": "nvapi-ignorado",
        }
        capturado = {}

        def _fake_chat_openai(**kwargs):
            capturado.update(kwargs)
            return _LLMFalso("ok")

        with patch.dict(os.environ, env_limpo, clear=True), \
             patch.object(pipeline, "ChatOpenAI", side_effect=_fake_chat_openai), \
             redirect_stdout(io.StringIO()):
            pipeline.obter_llm()
        self.assertEqual(capturado["api_key"], "sk-deepseek")
        self.assertEqual(capturado["base_url"], "https://api.deepseek.com")
        self.assertEqual(capturado["model"], "deepseek-flash")

    def test_usar_local_forca_ollama_mesmo_com_chaves_de_api(self):
        import os

        env_limpo = {
            "USAR_LOCAL": "1",
            "NVIDIA_API_KEY": "nvapi-teste",
            "GOOGLE_API_KEY": "google-teste",
        }
        local_falso = _LLMFalso("local")
        with patch.dict(os.environ, env_limpo, clear=True), \
             patch.object(pipeline, "_criar_llm_local", return_value=local_falso) as criar_local, \
             patch.object(pipeline, "ChatOpenAI") as openai_cls, \
             patch.object(pipeline, "ChatGoogleGenerativeAI") as gemini_cls, \
             redirect_stdout(io.StringIO()):
            llm = pipeline.obter_llm()
        self.assertIs(llm, local_falso)
        criar_local.assert_called_once()
        openai_cls.assert_not_called()
        gemini_cls.assert_not_called()

    def test_sem_chaves_continua_usando_ollama_local(self):
        import os

        local_falso = _LLMFalso("local")
        with patch.dict(os.environ, {}, clear=True), \
             patch.object(pipeline, "_criar_llm_local", return_value=local_falso) as criar_local, \
             redirect_stdout(io.StringIO()):
            llm = pipeline.obter_llm()
        self.assertIs(llm, local_falso)
        criar_local.assert_called_once()

    def test_chat_openai_recebe_mensagens_system_human_e_nao_passa_por_hibrido(self):
        ChatOpenAIFalso = type("ChatOpenAI", (_LLMFalso,), {})
        llm = ChatOpenAIFalso("Resposta via NVIDIA NIM.")
        local = _LLMFalso("Local nao chamado.")
        with patch.object(pipeline, "_criar_llm_local", return_value=local), \
             patch.object(pipeline, "_recuperar_contexto", return_value=([], [], [], set())), \
             redirect_stdout(io.StringIO()):
            r = pipeline.gerar_codigo(
                "What is TPZGeoMesh?",
                llm=llm, headers_db=MockDB(), examples_db=MockDB(),
                whitelist={"TPZGeoMesh"}, headers_whitelist={"pzgmesh.h"},
                system_base="system",
            )
        self.assertEqual(local.prompts, [])
        self.assertEqual(r["resposta"], "Resposta via NVIDIA NIM.")
        self.assertIsInstance(llm.prompts[0], list)
        self.assertEqual(llm.prompts[0][0], ("system", "system"))
        self.assertEqual(llm.prompts[0][1][0], "human")

    def test_chat_openai_cai_para_local_em_rate_limit_sem_sobrescrever_ctx(self):
        class _OpenAIFalhaRateLimit:
            model_name = "mistralai/mistral-large-4-1t-a52b"

            def stream(self, prompt):
                raise RuntimeError("Rate limit exceeded")

        OpenAIFalha = type("ChatOpenAI", (_OpenAIFalhaRateLimit,), {})
        ctx = pipeline.PipelineContext(
            llm=OpenAIFalha(), headers_db=MockDB(), examples_db=MockDB(), wiki_db=None,
            whitelist={"TPZGeoMesh"}, headers_whitelist={"pzgmesh.h"},
            methods_whitelist=set(), class_header_index={}, class_methods_index={},
            collisions={}, renames={}, legacy_classes=set(), system_base="system",
        )
        llm_original = ctx.llm
        fallback_llm = _LLMFalso("Fallback local ok.")
        with patch.object(pipeline, "_criar_llm_local", return_value=fallback_llm), \
             redirect_stdout(io.StringIO()):
            r = pipeline.gerar_codigo("What is TPZGeoMesh?", ctx)
        self.assertEqual(r["resposta"], "Fallback local ok.")
        self.assertIs(ctx.llm, llm_original)

    def test_chave_cache_suporta_model_name(self):
        class _SomenteModelName:
            model_name = "mistralai/mistral-large-4-1t-a52b"
            temperature = 0.1

        chave = pipeline.llm_cache._chave_llm(_SomenteModelName())
        self.assertIn("mistralai/mistral-large-4-1t-a52b", chave)
        self.assertIn("0.1", chave)


class TestProsaVsCodigoNaValidacao(unittest.TestCase):
    def test_prosa_nao_injeta_include_nem_dispara_regra_semantica(self):
        resposta = (
            "```cpp\n"
            '#include "DarcyFlow/TPZDarcyFlow.h"\n'
            "auto *mat = new TPZDarcyFlow(1, 2);\n"
            "mat->SetConstantPermeability(1.0);\n"
            "```\n\n"
            "Note: do not use `TPZHybridDarcyFlow` or `TPZMixedDarcyFlow` for H1 Darcy.\n"
        )
        chi = {
            "TPZDarcyFlow": "Material/DarcyFlow/TPZDarcyFlow.h",
            "TPZHybridDarcyFlow": "Material/DarcyFlow/TPZHybridDarcyFlow.h",
            "TPZMixedDarcyFlow": "Material/DarcyFlow/TPZMixedDarcyFlow.h",
        }
        v = pipeline._verificar_resposta(
            resposta,
            whitelist={"TPZDarcyFlow", "TPZHybridDarcyFlow", "TPZMixedDarcyFlow"},
            headers_whitelist={"TPZDarcyFlow.h", "TPZHybridDarcyFlow.h", "TPZMixedDarcyFlow.h"},
            methods_whitelist={"SetConstantPermeability"},
            class_header_index=chi,
            class_methods_index={"TPZDarcyFlow": {"SetConstantPermeability": {"min_args": 1, "max_args": 1}}},
            collisions={}, renames={}, legacy_classes=set(), destinos=set(),
            pergunta="Write complete C++ code to solve a 2D Darcy flow problem in H1 space.",
        )
        self.assertNotIn("TPZHybridDarcyFlow.h", v["resposta"])
        self.assertEqual(v["includes_por_classe"], {})
        self.assertEqual(v["erros_semanticos"], [])
        self.assertTrue(v["nomes_ok"])

    def test_include_citado_na_prosa_fora_do_bloco_nao_e_flagado(self):
        resposta = (
            "```cpp\n"
            '#include "TPZLinearAnalysis.h"\n'
            "int x = 0;\n"
            "```\n\n"
            'Note: `#include "pzanalysis.h"` was removed because that header does not exist.\n'
        )
        v = pipeline._verificar_resposta(
            resposta,
            whitelist={"TPZLinearAnalysis"},
            headers_whitelist={"TPZLinearAnalysis.h"},
            methods_whitelist=set(),
            class_header_index={"TPZLinearAnalysis": "Analysis/TPZLinearAnalysis.h"},
            class_methods_index={}, collisions={}, renames={}, legacy_classes=set(), destinos=set(),
        )
        self.assertEqual(v["includes"], {})
        self.assertTrue(v["nomes_ok"])

    def test_classe_inexistente_da_pergunta_negada_em_prosa_nao_e_alucinacao(self):
        resposta = (
            "The class **TPZNavierStokes does not exist** in NeoPZ. "
            "There is no built-in Navier-Stokes material in the library."
        )
        v = pipeline._verificar_resposta(
            resposta,
            whitelist={"TPZGeoMesh", "TPZMatPoisson"},
            headers_whitelist={"pzgmesh.h"},
            methods_whitelist=set(),
            class_header_index={}, class_methods_index={},
            collisions={}, renames={}, legacy_classes=set(), destinos=set(),
            pergunta="How do I use TPZNavierStokes for cavity flow?",
        )
        self.assertEqual(v["alucinacoes"], [])
        self.assertTrue(v["valido"])

    def test_classe_inexistente_em_codigo_ou_sem_negacao_continua_alucinacao(self):
        # Em bloco de código, mesmo negada na prosa, continua alucinação
        com_codigo = (
            "TPZNavierStokes does not exist, but here is code:\n\n"
            "```cpp\nauto *m = new TPZNavierStokes();\n```\n"
        )
        v1 = pipeline._verificar_resposta(
            com_codigo,
            whitelist={"TPZGeoMesh"}, headers_whitelist=set(), methods_whitelist=set(),
            class_header_index={}, class_methods_index={},
            collisions={}, renames={}, legacy_classes=set(), destinos=set(),
            pergunta="How do I use TPZNavierStokes?",
        )
        self.assertIn("TPZNavierStokes", v1["alucinacoes"])

        # Em prosa afirmando que existe (sem negação), continua alucinação
        sem_negacao = "Use TPZNavierStokes to solve the cavity flow problem."
        v2 = pipeline._verificar_resposta(
            sem_negacao,
            whitelist={"TPZGeoMesh"}, headers_whitelist=set(), methods_whitelist=set(),
            class_header_index={}, class_methods_index={},
            collisions={}, renames={}, legacy_classes=set(), destinos=set(),
            pergunta="How do I use TPZNavierStokes?",
        )
        self.assertIn("TPZNavierStokes", v2["alucinacoes"])

        # Classe inventada que NÃO estava na pergunta continua alucinação mesmo negada
        nao_perguntada = "TPZInventada does not exist in NeoPZ."
        v3 = pipeline._verificar_resposta(
            nao_perguntada,
            whitelist={"TPZGeoMesh"}, headers_whitelist=set(), methods_whitelist=set(),
            class_header_index={}, class_methods_index={},
            collisions={}, renames={}, legacy_classes=set(), destinos=set(),
            pergunta="How do I solve cavity flow?",
        )
        self.assertIn("TPZInventada", v3["alucinacoes"])

    def test_no_longer_exist_e_stem_de_header_em_prosa_nao_sao_alucinacao(self):
        v1 = pipeline._verificar_resposta(
            "`TPZMatLaplacian` is part of the old NeoPZ API and no longer exists in develop.",
            whitelist={"TPZMatPoisson"}, headers_whitelist=set(), methods_whitelist=set(),
            class_header_index={}, class_methods_index={},
            collisions={}, renames={}, legacy_classes=set(), destinos=set(),
            pergunta="Show me how to use TPZMatLaplacian in modern NeoPZ.",
        )
        self.assertEqual(v1["alucinacoes"], [])
        self.assertTrue(v1["valido"])

        v2 = pipeline._verificar_resposta(
            "Sparse matrices live in `TPZYSMPMatrix` and hashes in `TPZHash`.",
            whitelist={"TPZSpStructMatrix"},
            headers_whitelist={"TPZYSMPMatrix.h", "TPZHash.h"},
            methods_whitelist=set(),
            class_header_index={}, class_methods_index={},
            collisions={}, renames={}, legacy_classes=set(), destinos=set(),
            pergunta="Compare structural matrices in NeoPZ.",
        )
        self.assertEqual(v2["alucinacoes"], [])
        self.assertTrue(v2["valido"])

    def test_reticencias_em_chamada_ilustrativa_nao_geram_erro_de_aridade(self):
        resposta = (
            "Never allocate on stack: `TPZMatPoisson mat(...);`.\n\n"
            "```cpp\nauto *g = TPZGeoMeshTools::CreateGeoMeshOnGrid(...);\n```\n"
        )
        _, aridade = pipeline._validar_metodos(
            resposta,
            methods_whitelist={"CreateGeoMeshOnGrid", "TPZMatPoisson"},
            whitelist={"TPZGeoMeshTools", "TPZMatPoisson"},
            class_methods_index={
                "TPZGeoMeshTools": {"CreateGeoMeshOnGrid": {"min_args": 7, "max_args": 7}},
                "TPZMatPoisson": {"TPZMatPoisson": {"min_args": 2, "max_args": 2}},
            },
        )
        self.assertEqual(aridade, [])

    def test_corrigir_include_chutado_pelo_nome_da_classe(self):
        codigo = '```cpp\n#include "TPZFMatrix.h"\nint x = 0;\n```\n'
        novo, corr = pipeline.correction._corrigir_includes_automaticamente(
            codigo,
            class_header_index={"TPZFMatrix": "Matrix/pzfmatrix.h"},
            collisions={},
            headers_whitelist={"pzfmatrix.h"},
        )
        self.assertIn('#include "pzfmatrix.h"', novo)
        self.assertNotIn("TPZFMatrix.h", novo)
        self.assertTrue(any("pzfmatrix.h" in c for c in corr))

    def test_ler_vtk_malha_geometrica_sem_point_data(self):
        import tempfile

        from pipeline.execucao import _ler_vtk

        conteudo = (
            "# vtk DataFile Version 3.0\n"
            "TPZGeoMesh VTK Visualization\n"
            "ASCII\n\n"
            "DATASET UNSTRUCTURED_GRID\n"
            "POINTS 14 float\n"
            "0 0 0\n"
            "CELL_DATA 6\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            arq = Path(tmp) / "gmesh.vtk"
            arq.write_text(conteudo, encoding="utf-8")
            info = _ler_vtk(arq)
        self.assertEqual(info["pontos"], 14)
        self.assertEqual(info["campos"], {})


class TestEscalonamentoRetry(unittest.TestCase):
    def _criar_chat_openai_fast(self):
        class ChatOpenAI:
            def __init__(self, extra_body=None):
                self.model = "nvidia/nemotron-3.5-super-vl-120b-a12b"
                self.temperature = 0.0
                self.extra_body = extra_body

            def model_copy(self, *, update=None):
                novo = ChatOpenAI(extra_body=self.extra_body)
                for k, v in (update or {}).items():
                    setattr(novo, k, v)
                return novo

        return ChatOpenAI(extra_body={"chat_template_kwargs": {"enable_thinking": False}})

    def test_tentativa_1_fica_rapida_e_tentativa_2_escalona_thinking(self):
        llm_fast = self._criar_chat_openai_fast()
        with patch.dict("os.environ", {"ESCALONAR_THINKING": "1"}, clear=False), \
             redirect_stdout(io.StringIO()):
            sel1, local1 = pipeline._selecionar_llm_tentativa(llm_fast, 1, False, [])
            sel2, local2 = pipeline._selecionar_llm_tentativa(llm_fast, 2, False, [])

        self.assertIs(sel1, llm_fast)
        self.assertFalse(local1)
        self.assertIsNot(sel2, llm_fast)
        self.assertFalse(local2)
        self.assertIsNone(sel2.extra_body)
        # Não muta o LLM original
        self.assertEqual(llm_fast.extra_body, {"chat_template_kwargs": {"enable_thinking": False}})
        # Chaves de cache distintas entre tentativa rápida e escalonada
        self.assertNotEqual(
            pipeline.llm_cache._chave_llm(sel1),
            pipeline.llm_cache._chave_llm(sel2),
        )

    def test_retry_preciso_usa_o_kimi_so_na_tentativa_2(self):
        llm_fast = self._criar_chat_openai_fast()
        llm_fast.model_name = llm_fast.model
        kimi = object()
        env = {"RETRY_PRECISO": "1", "ESCALONAR_THINKING": "1", "NVIDIA_API_KEY": "x"}
        with patch.dict("os.environ", env, clear=False), \
             patch.object(pipeline, "_LLM_PRECISO_RETRY", None), \
             patch.object(pipeline, "obter_llm", return_value=kimi) as obter, \
             redirect_stdout(io.StringIO()):
            sel1, _ = pipeline._selecionar_llm_tentativa(llm_fast, 1, False, [])
            sel2, _ = pipeline._selecionar_llm_tentativa(llm_fast, 2, False, [])
            sel3, _ = pipeline._selecionar_llm_tentativa(llm_fast, 3, False, [])
        self.assertIs(sel1, llm_fast)
        self.assertIs(sel2, kimi)
        obter.assert_called_once_with(pipeline.NVIDIA_MODEL_PRECISO)
        self.assertIsNot(sel3, kimi)            # a 3a volta ao Fast com thinking

    def test_retry_preciso_desligado_por_padrao(self):
        llm_fast = self._criar_chat_openai_fast()
        with patch.dict("os.environ", {"RETRY_PRECISO": "0"}, clear=False), \
             patch.object(pipeline, "obter_llm") as obter, redirect_stdout(io.StringIO()):
            pipeline._selecionar_llm_tentativa(llm_fast, 2, False, [])
        obter.assert_not_called()

    def test_escalonar_thinking_desligado_mantem_llm_fast(self):
        llm_fast = self._criar_chat_openai_fast()
        with patch.dict("os.environ", {"ESCALONAR_THINKING": "0"}, clear=False):
            sel2, local2 = pipeline._selecionar_llm_tentativa(llm_fast, 2, False, [])
        self.assertIs(sel2, llm_fast)
        self.assertFalse(local2)

    def test_preserva_outras_chaves_de_extra_body_ao_escalonar(self):
        llm_fast = self._criar_chat_openai_fast()
        llm_fast.extra_body = {
            "chat_template_kwargs": {"enable_thinking": False, "custom_flag": True},
            "top_k": 40,
        }
        escalonado = pipeline._desabilitar_fast_thinking(llm_fast)
        self.assertIsNotNone(escalonado)
        self.assertEqual(
            escalonado.extra_body,
            {"chat_template_kwargs": {"custom_flag": True}, "top_k": 40},
        )

    def test_escalonar_agente_acionado_so_quando_rag_falha_e_habilitado(self):
        class _LLMSempreAlucina:
            model = "fake-cloud"

            def invoke(self, _prompt):
                return "```cpp\nTPZClasseFalsa x;\n```"

        ctx = pipeline.PipelineContext(
            llm=_LLMSempreAlucina(),
            headers_db=MockDB(),
            examples_db=MockDB(),
            wiki_db=MockDB(),
            whitelist={"TPZGeoMesh"},
            headers_whitelist={"pzgmesh.h"},
            methods_whitelist=set(),
            class_header_index={"TPZGeoMesh": "Mesh/pzgmesh.h"},
            class_methods_index={},
            collisions={},
            renames={},
            legacy_classes=set(),
            system_base="sys",
        )
        resposta_agente = {
            "resposta": "```cpp\n#include \"pzgmesh.h\"\nTPZGeoMesh g;\n```",
            "valido": True,
            "tentativas": 1,
            "compilacao": {"status": "ok", "erros": [], "ignorados": 0},
            "diagnosticos": [],
        }

        with patch.dict("os.environ", {"ESCALONAR_AGENTE": "0"}, clear=False), \
             patch("pipeline.agent.gerar_codigo_agente", return_value=resposta_agente) as mock_ag, \
             patch.object(pipeline, "MAX_RETRIES", 0), \
             redirect_stdout(io.StringIO()):
            r_off = pipeline.gerar_codigo("Write complete C++ code for a 2D mesh", ctx)
        self.assertFalse(r_off["valido"])
        mock_ag.assert_not_called()

        with patch.dict("os.environ", {"ESCALONAR_AGENTE": "1"}, clear=False), \
             patch("pipeline.agent.gerar_codigo_agente", return_value=dict(resposta_agente)) as mock_ag, \
             patch.object(pipeline, "MAX_RETRIES", 0), \
             redirect_stdout(io.StringIO()):
            r_on = pipeline.gerar_codigo("Write complete C++ code for a 2D mesh", ctx)
        self.assertTrue(r_on["valido"])
        self.assertEqual(r_on["tentativas"], 2)
        mock_ag.assert_called_once()


class TestPolimentoValidacaoERetrieval(unittest.TestCase):
    def test_tentativa_2_valida_nao_e_abortada_por_diagnostico_identico(self):
        # Regressão: T1 falhava só por includes_por_classe; T2 corrigia e
        # ficava valido=True, mas o abort de diagnóstico idêntico rodava ANTES
        # de `if v["valido"]` e descartava a resposta aprovada.
        respostas = iter([
            "```cpp\nTPZGeoMesh g;\n```",
            '```cpp\n#include "pzgmesh.h"\nTPZGeoMesh g;\n```',
        ])

        class _LLMSequencial:
            model = "fake"

            def invoke(self, _prompt):
                return next(respostas)

        ctx = pipeline.PipelineContext(
            llm=_LLMSequencial(),
            headers_db=MockDB(),
            examples_db=MockDB(),
            wiki_db=MockDB(),
            whitelist={"TPZGeoMesh"},
            headers_whitelist={"pzgmesh.h"},
            methods_whitelist=set(),
            class_header_index={"TPZGeoMesh": "Mesh/pzgmesh.h"},
            class_methods_index={},
            collisions={},
            renames={},
            legacy_classes=set(),
            system_base="sys",
        )
        # Simula includes_por_classe na T1 sem auto-correção de include
        with patch.object(pipeline, "_corrigir_includes_automaticamente",
                          side_effect=lambda resp, *a, **kw: (resp, [])), \
             patch.object(pipeline, "_compilar_codigo",
                          return_value={"status": "ok", "erros": [], "ignorados": 0}), \
             redirect_stdout(io.StringIO()):
            r = pipeline.gerar_codigo("Create a TPZGeoMesh snippet", ctx)

        self.assertTrue(r["valido"])
        self.assertEqual(r["tentativas"], 2)
        self.assertTrue(r["diagnosticos"][0]["includes_por_classe"])
        self.assertEqual(r["diagnosticos"][1]["includes_por_classe"], {})

    def test_prosa_markdown_com_include_em_crase_inline_nao_e_tratada_como_codigo(self):
        prosa = (
            "## TPZDarcyFlow\n"
            '**Header:** `#include "DarcyFlow/TPZDarcyFlow.h"`\n'
            "**Constructor:** `TPZDarcyFlow(int id, int dim)`\n"
            "Uses `TPZCompMesh` and `TPZMultiphysicsCompMesh`.\n"
        )
        self.assertFalse(pipeline._resposta_contem_codigo(prosa))
        # C++ cru sem crases (como nos testes) continua sendo reconhecido como código
        self.assertTrue(pipeline._resposta_contem_codigo('#include "pzgmesh.h"\nTPZGeoMesh g;\n'))

    def test_material_customizado_com_new_material_copy_ctor_sem_falso_erro_aridade(self):
        codigo = (
            "```cpp\n"
            '#include "TPZMatBase.h"\n'
            "class TPZReactionDiffusionMat : public TPZMatBase<STATE> {\n"
            "    int fDim;\n"
            "public:\n"
            "    TPZReactionDiffusionMat(int id, int dim, STATE k, STATE f)\n"
            "        : TPZMatBase<STATE>(id), fDim(dim) {}\n"
            "    TPZMaterial *NewMaterial() const override {\n"
            "        return new TPZReactionDiffusionMat(*this);\n"
            "    }\n"
            "};\n"
            "int main() {\n"
            "    auto *mat = new TPZReactionDiffusionMat(1, 2, 1.0, 1.0);\n"
            "    return 0;\n"
            "}\n"
            "```\n"
        )
        # _extract_method_names não deve confundir `return new TPZReactionDiffusionMat(*this);`
        definidas = pipeline.cpp_parser.find_defined_tpz_classes(codigo)
        nomes_metodos = [m["name"] for m in definidas["TPZReactionDiffusionMat"]["metodos"]]
        self.assertNotIn("TPZReactionDiffusionMat", nomes_metodos)

        v = pipeline._verificar_resposta(
            codigo,
            whitelist={"TPZMatBase", "TPZMaterial"},
            headers_whitelist={"TPZMatBase.h"},
            methods_whitelist={"NewMaterial"},
            class_header_index={"TPZMatBase": "Material/TPZMatBase.h"},
            class_methods_index={"TPZMatBase": {"TPZMatBase": {"min_args": 1, "max_args": 1}}},
            collisions={}, renames={}, legacy_classes=set(), destinos=set(),
            pergunta="Write a custom reaction-diffusion material inheriting from TPZMatBase.",
        )
        self.assertEqual(v["erros_aridade"], [])
        self.assertEqual(v["alucinacoes"], [])

    def test_vtk_multiturno_aciona_e_prioriza_tpzvtkgeomesh(self):
        from langchain_core.documents import Document

        consulta = (
            "Write a short snippet creating a 2D geometric mesh (TPZGeoMesh TPZGeoMeshTools)\n"
            "Now refine it uniformly twice and export to VTK."
        )
        intencao = pipeline.retrieval._classes_por_intencao(consulta)
        self.assertIn("TPZVTKGeoMesh", intencao)

        todas = pipeline.find_tpz_classes_in_code(consulta) | intencao
        ordenadas = pipeline.retrieval._ordenar_classes_consulta(consulta, todas)
        self.assertEqual(ordenadas[0], "TPZVTKGeoMesh")

        # _buscar_cards não deve desperdiçar vagas com classes sem card
        card_vtk = Document(
            page_content="# TPZVTKGeoMesh",
            metadata={"tipo": "doc_card", "source": "wiki/classes/TPZVTKGeoMesh.md"},
        )

        class _WikiSoComVtk:
            def similarity_search(self, query, k=5, filter=None):
                return [card_vtk] if query == "TPZVTKGeoMesh" else []

        cards = pipeline.retrieval._buscar_cards(
            _WikiSoComVtk(),
            ["TPZSemCard1", "TPZSemCard2", "TPZSemCard3", "TPZVTKGeoMesh"],
            limite=3,
        )
        self.assertEqual(len(cards), 1)
        self.assertEqual(cards[0].metadata["source"], "wiki/classes/TPZVTKGeoMesh.md")


class TestCardDaClasseDoErro(unittest.TestCase):
    def test_retry_traz_card_existente_e_pula_o_que_ja_esta_no_contexto(self):
        from langchain_core.documents import Document

        def card(nome):
            return Document(page_content=f"# {nome}",
                            metadata={"tipo": "doc_card", "source": f"wiki/classes/{nome}.md"})

        class _Wiki:
            def similarity_search(self, query, k=5, filter=None):
                return [card(query)] if query in ("TPZCompEl", "TPZGeoMesh") else []

        cards = pipeline._cards_das_classes_do_erro(
            _Wiki(), {"TPZCompEl", "TPZGeoMesh", "TPZSemCard"}, [card("TPZGeoMesh")])
        self.assertEqual([d.metadata["source"] for d in cards], ["wiki/classes/TPZCompEl.md"])
        self.assertEqual(pipeline._cards_das_classes_do_erro(None, {"TPZCompEl"}, []), [])

    def test_bloco_de_retry_rotula_o_card(self):
        from langchain_core.documents import Document
        from pipeline.prompt import _montar_prompt

        doc = Document(page_content="# TPZCompEl - API card",
                       metadata={"tipo": "doc_card", "source": "wiki/classes/TPZCompEl.md"})
        prompt = _montar_prompt("q", "ctx", "sys", set(), set(), None, None, None, None, set(),
                                extras_docs=[doc])
        self.assertIn("[API card: TPZCompEl]", prompt)


class TestOrdemDasClassesNoRetrieval(unittest.TestCase):
    def test_classe_citada_pelo_nome_vem_antes_das_da_intencao(self):
        q = ("Write a complete NeoPZ program that computes the smallest eigenvalues of the "
             "Laplacian (generalised problem K x = lambda M x) using TPZLapackEigenSolver.")
        todas = pipeline.find_tpz_classes_in_code(q) | pipeline.retrieval._classes_por_intencao(q)
        ordem = pipeline.retrieval._ordenar_classes_consulta(q, todas)
        self.assertEqual(ordem[0], "TPZLapackEigenSolver")

    def test_intencao_especifica_antes_da_generica(self):
        q = ("In a custom NeoPZ material for mixed Darcy, what is datavec and how are the "
             "H(div) shape functions obtained from it?")
        ordem = pipeline.retrieval._classes_por_intencao_ordenadas(q)
        self.assertLess(ordem.index("TPZMixedDarcyFlow"), ordem.index("TPZCompMesh"))

    def test_eigen_biblioteca_nao_puxa_classes_de_autovalor(self):
        q = ("Does NeoPZ itself integrate with the Eigen library? Which CMake option "
             "enables it and which NeoPZ classes use Eigen?")
        classes = pipeline.retrieval._classes_por_intencao(q)
        self.assertIn("TPZEigenSparseMatrix", classes)
        self.assertNotIn("TPZEigenAnalysis", classes)
        q = "Compute the eigenvalues of the Laplacian with TPZLapackEigenSolver."
        self.assertNotIn("TPZEigenAnalysis", pipeline.retrieval._classes_por_intencao(q))


class TestReceitaEmPerguntaTeorica(unittest.TestCase):
    def _rodar(self, score_receita):
        from unittest.mock import patch
        from langchain_core.documents import Document
        receita = Document(page_content="# Complete recipe", metadata={
            "tipo": "doc_fluxo", "source": "wiki/flows/multiphysics-material-complete-recipe.md"})
        conceito = Document(page_content="# H(div)", metadata={
            "tipo": "doc_conceito", "source": "wiki/concepts/hdiv-space.md"})

        class _Db:
            def __init__(self, docs): self.docs = docs
            def max_marginal_relevance_search(self, q, k=4, fetch_k=8): return list(self.docs)
            def similarity_search(self, q, k=1, filter=None): return []

        def _rerank(pergunta, docs, top_k, minimo, nome):
            for d in docs:
                d.metadata["rerank_score"] = score_receita if d is receita else 0.0
            return [d for d in docs if d.metadata["rerank_score"] >= minimo][:top_k]

        with patch.object(pipeline.retrieval, "_rerank_docs", side_effect=_rerank):
            _, _, w, _ = pipeline.retrieval._recuperar_contexto(
                "What is datavec in a TPZMatCombinedSpacesT material?",
                _Db([]), _Db([]), _Db([receita, conceito]), explicativa=True)
        return [d.metadata["source"] for d in w]

    def test_receita_forte_entra(self):
        self.assertIn("wiki/flows/multiphysics-material-complete-recipe.md", self._rodar(6.3))

    def test_receita_fraca_fica_de_fora(self):
        self.assertNotIn("wiki/flows/multiphysics-material-complete-recipe.md", self._rodar(1.0))

if __name__ == "__main__":
    unittest.main()


class TestReceitaDaClasseRara(unittest.TestCase):
    """Rodada 4: a pergunta citava TPZLapackEigenSolver, mas a receita que mostra
    o fluxo (SetMatrixA/B, TPZVec<CSTATE>) perdia a vaga para receitas de
    Poisson, e a resposta não compilava 4 rodadas seguidas."""

    @staticmethod
    def _receita(nome, classes):
        from langchain_core.documents import Document
        return Document(page_content=nome, metadata={"tipo": "doc_fluxo", "source": nome,
                                                     "classes_usadas": ",".join(classes)})

    def _wiki(self, receitas):
        class _Wiki:
            def similarity_search(self, query, k=4, filter=None):
                return list(receitas)
        return _Wiki()

    def test_classe_em_uma_receita_puxa_a_receita(self):
        lapack = self._receita("lapack.md", ["TPZLapackEigenSolver", "TPZCompMesh"])
        outras = [self._receita(f"r{i}.md", ["TPZCompMesh"]) for i in range(5)]
        docs = pipeline.retrieval._receita_da_classe_rara(
            self._wiki(outras + [lapack]), "q", {"TPZLapackEigenSolver", "TPZCompMesh"})
        self.assertEqual([d.metadata["source"] for d in docs], ["lapack.md"])

    def test_classe_comum_nao_puxa_nada(self):
        outras = [self._receita(f"r{i}.md", ["TPZCompMesh"]) for i in range(5)]
        self.assertEqual(pipeline.retrieval._receita_da_classe_rara(
            self._wiki(outras), "q", {"TPZCompMesh"}), [])
