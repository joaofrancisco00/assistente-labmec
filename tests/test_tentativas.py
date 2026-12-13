"""Laço de tentativas (rodada 8): resposta vazia, limite de tempo do thinking,
escolha da melhor tentativa, aviso final por nome/regra e a frase genérica
"check the exact signature".

Rodar:  uv run python -m unittest tests.test_tentativas -v
"""
import io
import sys
import threading
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pipeline  # noqa: E402
from pipeline.limpeza import limpar_vazamentos  # noqa: E402


class _DB:
    def max_marginal_relevance_search(self, *a, **kw):
        return []

    def similarity_search(self, *a, **kw):
        return []


class _LLM:
    """Uma resposta por tentativa; guarda os prompts."""
    def __init__(self, *respostas):
        self.respostas = list(respostas)
        self.prompts = []

    def stream(self, prompt):
        self.prompts.append(prompt)
        yield self.respostas[min(len(self.prompts) - 1, len(self.respostas) - 1)]


def _codigo(linha):
    return ("Darcy:\n\n```cpp\n#include \"DarcyFlow/TPZDarcyFlow.h\"\n"
            f"TPZDarcyFlow *mat = new TPZDarcyFlow(1, 2);\n{linha}\n```\n")


A1 = _codigo("mat->SetElasticity(2.e3, 0.3);")
A2 = _codigo("mat->SetElasticity(1.e3, 0.2); // segunda")
INVENTADA = "Agora:\n\n```cpp\nTPZCoisaQueNaoExiste *mat = nullptr;\n```\n"
ERRO = "'class TPZDarcyFlow' has no member named 'SetElasticity'"


def _comp(*erros):
    return {"status": "erros" if erros else "ok", "erros": list(erros), "ignorados": 0}


def _gerar(llm, compilacoes, **patches):
    with redirect_stdout(io.StringIO()), \
         patch.object(pipeline, "validar_semantica", return_value=[]), \
         patch.object(pipeline.time, "sleep"), \
         patch.object(pipeline, "_compilar_codigo", side_effect=list(compilacoes)), \
         patch.multiple(pipeline, **patches) if patches else _nada():
        return pipeline.gerar_codigo(
            "material de darcy", llm=llm, headers_db=_DB(), examples_db=_DB(),
            whitelist={"TPZDarcyFlow"}, headers_whitelist={"TPZDarcyFlow.h"},
            system_base="sistema", methods_whitelist={"SetElasticity"},
        )


class _nada:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class TestRespostaVazia(unittest.TestCase):
    def test_deteccao(self):
        for texto in ("", "   \n", "```cpp\n```", "```\n\n```\n", None):
            with self.subTest(texto=texto):
                self.assertTrue(pipeline._resposta_vazia(texto))
        self.assertFalse(pipeline._resposta_vazia("Yes."))
        self.assertFalse(pipeline._resposta_vazia("```cpp\nint x;\n```"))

    def test_vazia_gasta_tentativa_e_volta_a_melhor_anterior(self):
        llm = _LLM(A1, "", "```cpp\n```")
        r = _gerar(llm, [_comp(ERRO)])
        self.assertIn("SetElasticity(2.e3", r["resposta"])
        self.assertEqual(r["tentativa_escolhida"], 1)
        self.assertEqual(len(llm.prompts), 3)
        self.assertIn("The answer was empty", llm.prompts[2] if isinstance(llm.prompts[2], str)
                      else str(llm.prompts[2]))

    def test_tudo_vazio_vira_mensagem_e_nao_texto_vazio(self):
        r = _gerar(_LLM(""), [])
        self.assertEqual(r["resposta"].strip(), pipeline.RESPOSTA_VAZIA_FINAL)
        self.assertFalse(r["valido"])


class TestMelhorTentativa(unittest.TestCase):
    def test_criterio_de_ordem(self):
        def v(comp="nao_executada", exe="nao_executada", nomes_ok=True, resposta="x", **kw):
            base = {"resposta": resposta, "nomes_ok": nomes_ok, "compilacao": {"status": comp, "erros": []},
                    "execucao": {"status": exe}, "alucinacoes": [], "includes": {}, "includes_por_classe": {},
                    "metodos_suspeitos": [], "erros_aridade": [], "enums_invalidos": {},
                    "erros_semanticos": []}
            base.update(kw)
            return pipeline._pontuar_tentativa(base)
        rodou = v("ok", "ok")
        caiu = v("ok", "crash")
        nomes = v()
        um_erro = v(nomes_ok=False, erros_semanticos=["a"])
        dois_erros = v(nomes_ok=False, erros_semanticos=["a", "b"])
        vazia = v("ok", "ok", resposta="")
        self.assertGreater(rodou, caiu)
        self.assertGreater(caiu, nomes)
        self.assertGreater(nomes, um_erro)
        self.assertGreater(um_erro, dois_erros)
        self.assertGreater(dois_erros, vazia)

    def test_entrega_a_melhor_e_nao_a_ultima(self):
        # Rodada 7 (r_viga_gravidade): a 1a tentativa quase certa; as seguintes
        # pioraram e a última era a entregue.
        llm = _LLM(A1, A2, INVENTADA)
        r = _gerar(llm, [_comp(ERRO), _comp(ERRO, "erro 2", "erro 3")])
        self.assertEqual(len(llm.prompts), 3)
        self.assertIn("SetElasticity(2.e3", r["resposta"])
        self.assertEqual(r["tentativa_escolhida"], 1)
        self.assertEqual(r["tentativas"], 3)

    def test_tentativa_posterior_melhor_vence(self):
        llm = _LLM(A1, A2, INVENTADA)
        r = _gerar(llm, [_comp(ERRO, "erro 2"), _comp(ERRO)])
        self.assertIn("// segunda", r["resposta"])
        self.assertEqual(r["tentativa_escolhida"], 2)


class TestLimiteThinking(unittest.TestCase):
    def test_tentativa_lenta_e_abandonada(self):
        principal, thinking = _LLM(A1), _LLM(INVENTADA)

        def selecionar(llm, tentativa, *a):
            return (principal if tentativa == 1 else thinking), False

        r = _gerar(principal, [_comp(ERRO)], _selecionar_llm_tentativa=selecionar,
                   THINKING_LIMITE_S=0)
        self.assertEqual(len(thinking.prompts), 1)  # uma só tentativa com thinking
        self.assertIn("SetElasticity(2.e3", r["resposta"])
        self.assertTrue(r["diagnosticos"][-1]["tempo_esgotado"])

    def test_timeout_de_rede_no_thinking_vira_tentativa_abandonada(self):
        # Rodada 8: com o thinking calado não chega pedaço nenhum; quem para a
        # espera é o timeout de rede, que antes derrubava a pergunta inteira.
        class APITimeoutError(Exception):
            pass

        class ChatOpenAI:
            def __init__(self):
                self.kwargs = []

            def stream(self, prompt, **kw):
                self.kwargs.append(kw)
                raise APITimeoutError("Request timed out.")
                yield  # pragma: no cover

        principal, thinking = _LLM(A1), ChatOpenAI()

        def selecionar(llm, tentativa, *a):
            return (principal if tentativa == 1 else thinking), False

        r = _gerar(principal, [_comp(ERRO)], _selecionar_llm_tentativa=selecionar,
                   THINKING_LIMITE_S=7)
        self.assertEqual(thinking.kwargs, [{"timeout": 7}])
        self.assertIn("SetElasticity(2.e3", r["resposta"])
        self.assertTrue(r["diagnosticos"][-1]["tempo_esgotado"])

    def test_fluxo_calado_e_cortado_pelo_prazo_de_parede(self):
        # Rodada 8: keep-alive sem conteúdo segura a conexão; nem o relógio
        # por pedaço nem o timeout de rede disparam (994 s com limite de 120 s).
        import time as _t

        class Calado:
            def __init__(self):
                self.prompts = []

            def stream(self, prompt, **kw):
                self.prompts.append(prompt)
                threading.Event().wait(3)  # time.sleep está dublado em _gerar
                yield INVENTADA

        principal, thinking = _LLM(A1), Calado()

        def selecionar(llm, tentativa, *a):
            return (principal if tentativa == 1 else thinking), False

        t0 = _t.monotonic()
        r = _gerar(principal, [_comp(ERRO)], _selecionar_llm_tentativa=selecionar,
                   THINKING_LIMITE_S=0.3)
        self.assertLess(_t.monotonic() - t0, 2.5)
        self.assertIn("SetElasticity(2.e3", r["resposta"])
        self.assertTrue(r["diagnosticos"][-1]["tempo_esgotado"])

    def test_com_prazo_repassa_pedacos_e_erros(self):
        import time as _t
        self.assertEqual(list(pipeline._com_prazo(iter("abc"), _t.monotonic() + 5)), ["a", "b", "c"])

        def quebra():
            yield "a"
            raise ValueError("x")
        with self.assertRaises(ValueError):
            list(pipeline._com_prazo(quebra(), _t.monotonic() + 5))

    def test_erro_que_nao_e_timeout_continua_subindo(self):
        class ChatOpenAI:
            def stream(self, prompt, **kw):
                raise ValueError("chave invalida")
                yield  # pragma: no cover

        principal, thinking = _LLM(A1), ChatOpenAI()
        with self.assertRaises(ValueError):
            _gerar(principal, [_comp(ERRO)],
                   _selecionar_llm_tentativa=lambda l, t, *a: ((principal if t == 1 else thinking), False))

    def test_sem_thinking_nao_ha_limite(self):
        llm = _LLM(A1, A2)
        r = _gerar(llm, [_comp(ERRO), _comp()], THINKING_LIMITE_S=0,
                   _escalonar_thinking_ativo=lambda: False)
        self.assertTrue(r["valido"])
        self.assertEqual(r["tentativas"], 2)


class TestAvisoNomesERegras(unittest.TestCase):
    def _res(self, **kw):
        base = {"resposta": "```cpp\nint main() {}\n```\n", "valido": False,
                "compilacao": {"status": "nao_executada"}, "execucao": {"status": "nao_executada"}}
        base.update(kw)
        return pipeline._anotar_falha_final(base)["resposta"]

    def test_nome_invalido(self):
        out = self._res(alucinacoes=["TPZFoo"], metodos_suspeitos=[("TPZBar", "Baz")])
        self.assertIn("Warning:", out)
        self.assertIn("TPZFoo", out)
        self.assertIn("TPZBar::Baz", out)

    def test_regra_semantica(self):
        self.assertIn("usage rule", self._res(erros_semanticos=["use val2"]))

    def test_aridade(self):
        self.assertIn("wrong number of arguments", self._res(erros_aridade=["X::Y got 3"]))

    def test_prosa_diz_answer(self):
        out = self._res(resposta="TPZFoo does that.", alucinacoes=["TPZFoo"])
        self.assertIn("this answer uses names", out)

    def test_valido_nao_ganha_aviso(self):
        self.assertNotIn("Warning", self._res(valido=True, erros_semanticos=["x"]))


class TestFraseAssinatura(unittest.TestCase):
    def test_remove_frase_generica(self):
        casos = {
            "Solves it. Check the exact signature of `SetDirect` in `pzstepsolver.h`.\n": "Solves it.\n",
            "Done.\n\n- Check the exact signature of `CreateBC` in `TPZMatPoisson.h` if it fails.\n- Real point.\n":
                "Done.\n\n- Real point.\n",
            "Ok. Check the exact constructor signature of `TPZVTKGenerator` in `Post/TPZVTKGenerator.h`.":
                "Ok.",
            "Pronto. Verifique a assinatura exata de `CreateBC` no cabeçalho `TPZMatPoisson.h`.": "Pronto.",
        }
        for entrada, saida in casos.items():
            with self.subTest(entrada=entrada):
                self.assertEqual(limpar_vazamentos(entrada), saida)

    def test_duvida_concreta_fica(self):
        texto = "Use PRefine. I am not sure whether `PRefine` also expands the solution.\n"
        self.assertEqual(limpar_vazamentos(texto), texto)

    def test_codigo_nao_e_tocado(self):
        texto = "```cpp\n// Check the exact signature of Foo in foo.h.\nint x;\n```\n"
        self.assertEqual(limpar_vazamentos(texto), texto)


if __name__ == "__main__":
    unittest.main()


class _LLMRepetindo:
    """Fluxo em pedaços pequenos: a 1a chamada entra num laço de #include
    (rodada 8, r_viga_gravidade); as seguintes devolvem A1."""
    def __init__(self, pedacos=20000):
        self.chamadas = 0
        self.consumidos = 0
        self.pedacos = pedacos

    def stream(self, prompt):
        self.chamadas += 1
        if self.chamadas == 1:
            yield "```cpp\n"
            for _ in range(self.pedacos):
                self.consumidos += 1
                yield '#include "pzgmesh.h"\n'
        else:
            yield A1


class TestRespostaDegenerada(unittest.TestCase):
    def test_deteccao(self):
        repetida = "Code:\n```cpp\n" + '#include "pzgmesh.h"\n#include "pzcmesh.h"\n' * 400
        self.assertTrue(pipeline._resposta_degenerada(repetida))
        self.assertFalse(pipeline._resposta_degenerada('#include "pzgmesh.h"\n' * 50))  # curta
        variada = "\n".join(f"node[{i}] = {{{i * 0.137:.4f}, {i * 1.91 % 7:.3f}}}; // n{i}" for i in range(400))
        self.assertFalse(pipeline._resposta_degenerada(variada))

    def test_laco_e_cortado_cedo_e_nao_vira_a_melhor(self):
        llm = _LLMRepetindo()
        r = _gerar(llm, [_comp()])
        self.assertLess(llm.consumidos, 2000)  # cortou nos primeiros ~8 mil caracteres
        self.assertNotIn('#include "pzgmesh.h"\n#include "pzgmesh.h"', r["resposta"])
        self.assertIn("SetElasticity(2.e3", r["resposta"])
        self.assertEqual(r["tentativas"], 2)


class TestBlocoNaoCpp(unittest.TestCase):
    def test_so_bash_nao_e_codigo(self):
        # Rodada 8 (r_erro_link): só um comando g++; a prosa cita classes, e a
        # checagem de headers rodava sobre ela e dava aviso falso.
        resposta = ("You are missing the library; `TPZMatPoisson<double>::TPZMatPoisson(int, int)` "
                    "lives in it.\n\n```bash\ng++ main.cpp -lneopz -o main\n```\n")
        self.assertFalse(pipeline._resposta_contem_codigo(resposta))
        self.assertTrue(pipeline._resposta_contem_codigo("```\nTPZGeoMesh *g = new TPZGeoMesh;\n```"))


class TestDuvidaDeApi(unittest.TestCase):
    def test_sai_duvida_sobre_forma_da_api_em_resposta_valida(self):
        texto = ("Call `PRefine(int)` and then `ExpandSolution()`. "
                 "I am not sure whether `PRefine` is declared on `TPZInterpolationSpace`.\n")
        r = pipeline._anotar_falha_final({"resposta": texto, "valido": True})
        self.assertEqual(r["resposta"], "Call `PRefine(int)` and then `ExpandSolution()`.\n")

    def test_duvida_de_comportamento_fica(self):
        texto = ("Positive means outward flux. I am not sure whether `ContributeBC` applies any "
                 "sign convention internally.\n")
        r = pipeline._anotar_falha_final({"resposta": texto, "valido": True})
        self.assertEqual(r["resposta"], texto)

    def test_resposta_invalida_nao_e_tocada(self):
        texto = "```cpp\nint x;\n```\nI am not sure whether `f` takes two arguments.\n"
        r = pipeline._anotar_falha_final({"resposta": texto, "valido": False,
                                          "compilacao": {"status": "erros"}})
        self.assertIn("not sure", r["resposta"])
