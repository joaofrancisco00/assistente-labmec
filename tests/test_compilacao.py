"""
Testes da compilação do código gerado (_compilar_codigo e auxiliares).

Os testes de MONTAGEM e FILTRO são puros e rodam em qualquer máquina. Os que
compilam de fato são pulados quando não há instalação do NeoPZ — que é a
situação de quem instalou pelo Caminho A do README.

Rodar:  python3 -m unittest discover -s tests -v
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pipeline

RAIZ = Path(__file__).resolve().parent.parent
TEM_NEOPZ = (pipeline._neopz_prefix() is not None
             and pipeline._compilador_disponivel() is not None)
precisa_neopz = unittest.skipUnless(
    TEM_NEOPZ, "sem instalação do NeoPZ/compilador — checagem de compilação é opcional")


def bloco(codigo: str) -> str:
    """Embrulha código como o modelo entrega: prosa + bloco cercado."""
    return f"Segue o exemplo:\n\n```cpp\n{codigo}\n```\n\nEspero ter ajudado."


class TestExtracaoDeBlocos(unittest.TestCase):
    def test_bloco_cpp_e_extraido(self):
        self.assertEqual(pipeline._extrair_blocos_codigo(bloco("int x = 1;")), "int x = 1;")

    def test_blocos_de_shell_sao_ignorados(self):
        # O modelo às vezes ensina a compilar junto com o código; ```bash não
        # é C++ e compilá-lo geraria erro inventado
        resposta = "Compile assim:\n\n```bash\ncmake --build .\n```\n"
        self.assertEqual(pipeline._extrair_blocos_codigo(resposta), "")

    def test_blocos_multiplos_sao_juntados_na_ordem(self):
        resposta = ("Primeiro a malha:\n\n```cpp\nTPZGeoMesh *g = nullptr;\n```\n"
                    "Depois o material:\n\n```cpp\nint id = 1;\n```\n")
        self.assertEqual(pipeline._extrair_blocos_codigo(resposta),
                         "TPZGeoMesh *g = nullptr;\nint id = 1;")

    def test_prosa_sem_bloco_nao_tem_codigo(self):
        resposta = "A classe TPZGeoMesh guarda a malha geométrica e seus nós."
        self.assertEqual(pipeline._extrair_blocos_codigo(resposta), "")


class TestMontagemDaTU(unittest.TestCase):
    def test_trecho_solto_e_envolvido_em_main(self):
        tu = pipeline._montar_tu('#include "pzgmesh.h"\nTPZGeoMesh *g = new TPZGeoMesh();')
        self.assertIn("int main()", tu)
        self.assertLess(tu.index('#include "pzgmesh.h"'), tu.index("int main()"))

    def test_programa_completo_nao_ganha_segundo_main(self):
        codigo = '#include "pzgmesh.h"\nint main() {\n    return 0;\n}'
        self.assertEqual(pipeline._montar_tu(codigo).count("int main"), 1)

    def test_definicao_de_funcao_nao_e_aninhada(self):
        # C++ não aceita função dentro de função: envolver isto num main daria
        # "a function-definition is not allowed here" — erro nosso, não do modelo
        codigo = 'TPZGeoMesh *CriaMalha(int n) {\n    return nullptr;\n}'
        tu = pipeline._montar_tu(codigo)
        self.assertLess(tu.index("CriaMalha"), tu.index("int main"))

    def test_includes_sobem_e_sao_deduplicados(self):
        codigo = ('#include "pzgmesh.h"\nint a = 1;\n#include "pzcmesh.h"\n'
                  '#include "pzgmesh.h"\nint b = 2;')
        tu = pipeline._montar_tu(codigo)
        self.assertEqual(tu.count('#include "pzgmesh.h"'), 1)
        self.assertLess(tu.index('#include "pzcmesh.h"'), tu.index("int main()"))


class TestFiltroDeDiagnosticos(unittest.TestCase):
    def test_metodo_inexistente_na_classe_e_alucinacao(self):
        self.assertTrue(pipeline._erro_denuncia_alucinacao(
            "'class TPZDarcyFlow' has no member named 'SetElasticity'"))
        self.assertTrue(pipeline._erro_denuncia_alucinacao(
            "no member named 'SetElasticity' in 'TPZDarcyFlow'"))  # redação do clang

    def test_header_inexistente_e_alucinacao(self):
        self.assertTrue(pipeline._erro_denuncia_alucinacao(
            "TPZMatPoisson.h: No such file or directory"))

    def test_classe_inexistente_e_alucinacao(self):
        self.assertTrue(pipeline._erro_denuncia_alucinacao(
            "'TPZMatLaplacian' was not declared in this scope"))

    def test_variavel_do_contexto_omitido_e_artefato(self):
        # O trecho referencia algo definido "acima", que o modelo não colou.
        # Tratar isso como alucinação gastaria retry sem motivo — o critério
        # é conservador: só nome TPZ conta
        self.assertFalse(pipeline._erro_denuncia_alucinacao(
            "'gmesh' was not declared in this scope"))

    def test_recorte_truncado_e_artefato(self):
        self.assertFalse(pipeline._erro_denuncia_alucinacao(
            "expected '}' at end of input"))
        self.assertFalse(pipeline._erro_denuncia_alucinacao(
            "a function-definition is not allowed here before '{' token"))


class TestCompilacaoSemAmbiente(unittest.TestCase):
    def test_prosa_nao_dispara_compilacao(self):
        r = pipeline._compilar_codigo("TPZGeoMesh guarda a malha geométrica.")
        self.assertEqual(r["status"], "sem_codigo")


@precisa_neopz
class TestCompilacaoDeVerdade(unittest.TestCase):
    def test_receitas_de_referencia_compilam(self):
        # As 4 receitas são o padrão-ouro do projeto: se alguma parar de
        # compilar, a wiki gerada a partir dela ensina código quebrado
        receitas = sorted(RAIZ.glob("reference_solutions/task_*/*.cpp"))
        self.assertGreaterEqual(len(receitas), 4, "esperado pelo menos 4 receitas em reference_solutions/")
        for cpp in receitas:
            with self.subTest(receita=cpp.name):
                r = pipeline._compilar_codigo(bloco(cpp.read_text(encoding="utf-8")))
                self.assertEqual(r["status"], "ok", r["erros"])

    def test_metodo_de_outra_classe_e_pego(self):
        # O buraco que a whitelist global de métodos deixa de propósito:
        # SetElasticity existe (em TPZElasticity2D), então o validador de nomes
        # aprova esta chamada num material de Darcy. O compilador não.
        codigo = ('#include "DarcyFlow/TPZDarcyFlow.h"\n'
                  'auto *mat = new TPZDarcyFlow(1, 2);\n'
                  'mat->SetElasticity(2.e3, 0.3);')
        r = pipeline._compilar_codigo(bloco(codigo))
        self.assertEqual(r["status"], "erros")
        self.assertTrue(any("SetElasticity" in e for e in r["erros"]), r["erros"])

    def test_assinatura_errada_de_construtor_e_pega(self):
        # TPZElasticity2D(id, dim) é a alucinação que a própria receita task_04
        # lista como comum — a classe existe, a whitelist aprova
        codigo = ('#include "Elasticity/TPZElasticity2D.h"\n'
                  'auto *mat = new TPZElasticity2D(1, 2);')
        r = pipeline._compilar_codigo(bloco(codigo))
        self.assertEqual(r["status"], "erros")

    def test_include_sem_prefixo_de_familia_e_pego(self):
        # Headers de material da API nova moram em subpasta; o basename
        # sozinho não compila (ver _include_para_header)
        codigo = '#include "TPZMatPoisson.h"\nint x = 1;'
        r = pipeline._compilar_codigo(bloco(codigo))
        self.assertEqual(r["status"], "erros")
        self.assertTrue(any("TPZMatPoisson.h" in e for e in r["erros"]), r["erros"])

    def test_trecho_parcial_valido_compila(self):
        # Resposta típica: sem main, sem programa completo, mas API correta
        codigo = ('#include "pzgmesh.h"\n'
                  'TPZGeoMesh *gmesh = new TPZGeoMesh();\n'
                  'gmesh->SetDimension(2);')
        r = pipeline._compilar_codigo(bloco(codigo))
        self.assertEqual(r["status"], "ok", r["erros"])

    def test_variavel_convencional_ganha_stub_e_compila(self):
        # O snippet diz "assumindo gmesh = TPZGeoMesh" sem declarar: o stub
        # `extern` deixa o g++ checar a chamada em vez de tudo virar
        # artefato do recorte — e a chamada é legítima, então 'ok'
        codigo = '#include "pzgmesh.h"\ngmesh->BuildConnectivity();'
        r = pipeline._compilar_codigo(bloco(codigo))
        self.assertEqual(r["status"], "ok", r["erros"])

    def test_stub_an_tem_espaco_entre_tipo_e_nome(self):
        # Regressão: tipos sem '*' (TPZLinearAnalysis) geravam `extern TPZLinearAnalysisan;`
        codigo = (
            '#include "TPZVTKGenerator.h"\n'
            '#include "TPZLinearAnalysis.h"\n'
            '#include "pzvec.h"\n'
            '#include <string>\n'
            'TPZVec<std::string> fields = {"Solution"};\n'
            'TPZVTKGenerator vtk(an.Mesh(), fields, "out", 1);\n'
            'vtk.Do();'
        )
        r = pipeline._compilar_codigo(bloco(codigo))
        self.assertEqual(r["status"], "ok", r["erros"])

    def test_multiplos_blocos_ilustrativos_com_redeclaracao_compilam_isolados(self):
        # Resposta teórica com 2 mini-exemplos declarando a mesma variável `an`,
        # com o #include apenas no primeiro bloco.
        resposta = (
            "Exemplo 1:\n\n```cpp\n"
            '#include "TPZLinearAnalysis.h"\n'
            "TPZLinearAnalysis an(cmesh);\n"
            "```\n\nExemplo 2:\n\n```cpp\n"
            "TPZLinearAnalysis an(cmesh);\n"
            "```\n"
        )
        r = pipeline._compilar_codigo(resposta)
        self.assertEqual(r["status"], "ok", r["erros"])

    def test_variavel_desconhecida_continua_inconclusiva(self):
        # Nome fora do mapa de stubs convencionais: sem declaração possível,
        # segue artefato do recorte — 'inconclusivo', nunca 'erros'
        codigo = '#include "pzgmesh.h"\nmalha->BuildConnectivity();'
        r = pipeline._compilar_codigo(bloco(codigo))
        self.assertEqual(r["status"], "inconclusivo", r["erros"])
        self.assertGreater(r["ignorados"], 0)

    def test_metodo_inventado_em_stub_e_pego(self):
        # Sem o stub, 'cmesh' não declarado virava artefato e o método
        # inventado (AddConnect) passava batido como 'inconclusivo'
        codigo = '#include "pzcmesh.h"\ncmesh->AddConnect(nullptr);'
        r = pipeline._compilar_codigo(bloco(codigo))
        self.assertEqual(r["status"], "erros")
        self.assertTrue(any("AddConnect" in e for e in r["erros"]), r["erros"])

    def test_erro_citando_tipo_tpz_nao_e_artefato(self):
        # "cannot convert 'int' to 'const TPZMatrixSolver<double>&'" não é
        # diagnóstico de alucinação nem símbolo não-declarado — antes virava
        # 'inconclusivo' e o selo saía em cima de código errado
        codigo = ('#include "pzstepsolver.h"\n'
                  '#include "TPZLinearAnalysis.h"\n'
                  'void Configura(TPZLinearAnalysis &an) {\n'
                  '    TPZStepSolver<STATE> cg;\n'
                  '    cg.SetCG(10, 1, 1e-8, 0);\n'
                  '    an.SetSolver(cg);\n'
                  '}')
        r = pipeline._compilar_codigo(bloco(codigo))
        self.assertEqual(r["status"], "erros", r)
        self.assertTrue(any("TPZMatrixSolver" in e for e in r["erros"]), r["erros"])

    PROGRAMA_SEM_INCLUDE = ('#include "pzgmesh.h"\n'
                            '#include "TPZAcademicGeoMesh.h"\n'
                            'int main() {\n'
                            '    TPZGeoMesh *g = new TPZGeoMesh();\n'
                            '    auto tipo = MMeshType::EHexahedral;\n'
                            '    return 0;\n'
                            '}')

    def test_programa_completo_nao_tem_recorte_para_culpar(self):
        r = pipeline._compilar_codigo(bloco(self.PROGRAMA_SEM_INCLUDE))
        self.assertEqual(r["status"], "erros")
        self.assertTrue(any("MMeshType" in e for e in r["erros"]), r["erros"])

    def test_programa_com_trecho_extra_continua_conservador(self):
        resposta = (bloco(self.PROGRAMA_SEM_INCLUDE.replace(
                        "int main", '#include "MMeshType.h"\nint main'))
                    + "\nAlternatively:\n\n```cpp\ngmesh->BuildConnectivity();\n```\n")
        r = pipeline._compilar_codigo(resposta)
        self.assertEqual(r["status"], "inconclusivo", r["erros"])


@unittest.skipUnless(pipeline.METHODS_WHITELIST_FILE.exists(),
                     "whitelist de métodos não gerada (rode indexer.py)")
@precisa_neopz
class TestContrasteComWhitelist(unittest.TestCase):
    def test_whitelist_aprova_o_que_o_compilador_recusa(self):
        # Documenta a lacuna que motiva a compilação no loop. Se um dia este
        # teste falhar porque a whitelist REPROVOU, a detecção por classe
        # passou a existir e vale reavaliar o custo/benefício.
        codigo = ('#include "DarcyFlow/TPZDarcyFlow.h"\n'
                  'auto *mat = new TPZDarcyFlow(1, 2);\n'
                  'mat->SetElasticity(2.e3, 0.3);')
        aprovado_pela_whitelist, _ = pipeline._validar_metodos(
            codigo,
            pipeline._carregar_methods_whitelist(),
            pipeline._carregar_whitelist(),
            pipeline._carregar_class_methods_index(),
        )
        self.assertEqual(aprovado_pela_whitelist, [])
        self.assertEqual(pipeline._compilar_codigo(bloco(codigo))["status"], "erros")


if __name__ == "__main__":
    unittest.main()
