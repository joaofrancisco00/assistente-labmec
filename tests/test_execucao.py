"""
Execução do programa gerado e CMakeLists.txt para o aluno (pipeline/execucao.py).

Compilar não pega bug de runtime (ex.: SetElasticity compila, roda e grava
tensões zeradas; alocação manual de nós errada). Executar é opt-in
(EXECUTAR_CODIGO=1): roda código gerado pelo modelo na máquina.

Os testes que compilam/executam de verdade são pulados sem NeoPZ instalado.

Rodar:  python3 -m unittest discover -s tests -v
"""
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pipeline
from pipeline import execucao

RAIZ = Path(__file__).resolve().parent.parent
TEM_NEOPZ = (pipeline._neopz_prefix() is not None
             and pipeline._compilador_disponivel() is not None)
precisa_neopz = unittest.skipUnless(TEM_NEOPZ, "sem instalação do NeoPZ/compilador")

PROGRAMA_OK = '#include <iostream>\nint main() {\n    std::cout << "ola" << std::endl;\n    return 0;\n}'


def bloco(codigo: str) -> str:
    return f"Segue o programa:\n\n```cpp\n{codigo}\n```\n"


class TestCMakeLists(unittest.TestCase):
    def test_conteudo_segue_a_receita_de_referencia(self):
        texto = execucao._gerar_cmakelists("meu_prog")
        self.assertIn("find_package(NeoPZ REQUIRED)", texto)
        self.assertIn("add_executable(meu_prog main.cpp)", texto)
        self.assertIn("target_link_libraries(meu_prog PRIVATE NeoPZ::pz)", texto)
        self.assertIn("CMAKE_CXX_STANDARD 17", texto)

    def test_instrucoes_usam_a_instalacao_encontrada(self):
        with patch.object(execucao, "_neopz_prefix", return_value=Path("/opt/pz")):
            texto = execucao._instrucoes_cmake(bloco(PROGRAMA_OK))
        self.assertIn("-DNeoPZ_DIR=/opt/pz/lib/cmake/neopz", texto)
        self.assertIn("```cmake", texto)

    def test_sem_instalacao_usa_marcador(self):
        with patch.object(execucao, "_neopz_prefix", return_value=None):
            texto = execucao._instrucoes_cmake(bloco(PROGRAMA_OK))
        self.assertIn("-DNeoPZ_DIR=/path/to/neopz/lib/cmake/neopz", texto)

    def test_so_programa_completo_recebe_cmake(self):
        self.assertEqual(execucao._instrucoes_cmake("Só prosa."), "")
        self.assertEqual(execucao._instrucoes_cmake(bloco("int x = 1;")), "")


class TestLeituraDaInstalacao(unittest.TestCase):
    def test_biblioteca_e_definicoes_vem_dos_targets(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "lib" / "cmake" / "neopz"
            cfg.mkdir(parents=True)
            (cfg / "NeoPZTargets.cmake").write_text(
                'INTERFACE_COMPILE_DEFINITIONS "\\$<\\$<CONFIG:RELEASE>:PZNODEBUG>;PZ_USING_LAPACK"\n')
            (cfg / "NeoPZTargets-relwithdebinfo.cmake").write_text(
                'IMPORTED_LOCATION_RELWITHDEBINFO "${_IMPORT_PREFIX}/pz/lib/libpz.dylib"\n')
            self.assertEqual(execucao._definicoes(Path(tmp)), ["-DPZ_USING_LAPACK"])
            self.assertEqual(execucao._biblioteca_pz(Path(tmp)), Path(tmp) / "pz/lib/libpz.dylib")


class TestQuandoNaoExecuta(unittest.TestCase):
    def test_trecho_e_prosa_nao_se_aplicam(self):
        for resposta in ("Só prosa.", bloco("int x = 1;"),
                         bloco(PROGRAMA_OK) + "\n```cpp\nint y = 2;\n```\n"):
            with self.subTest(resposta=resposta[:20]):
                self.assertEqual(execucao._executar_codigo(resposta)["status"], "nao_aplicavel")

    def test_sem_neopz_fica_indisponivel(self):
        with patch.object(execucao, "_neopz_prefix", return_value=None):
            self.assertEqual(execucao._executar_codigo(bloco(PROGRAMA_OK))["status"], "indisponivel")


@precisa_neopz
class TestExecucaoDeVerdade(unittest.TestCase):
    def _rodar(self, codigo, **kw):
        return execucao._executar_codigo(bloco(codigo), **kw)

    def test_receitas_de_referencia_executam(self):
        for cpp in sorted(RAIZ.glob("reference_solutions/task_*/*.cpp")):
            with self.subTest(receita=cpp.name):
                codigo = cpp.read_text(encoding="utf-8")
                if cpp.name == "gmsh_reader.cpp":
                    # a receita lê square.msh via argv/default — aponta o
                    # caminho absoluto porque o teste roda num diretório temp
                    codigo = codigo.replace(
                        '"square.msh"', f'"{(cpp.parent / "square.msh").as_posix()}"')
                r = self._rodar(codigo)
                self.assertEqual(r["status"], "ok", r)

    def test_vtk_gerado_aparece_nos_arquivos(self):
        r = self._rodar((RAIZ / "reference_solutions/task_03_poisson2d/poisson.cpp").read_text())
        self.assertTrue(any(a.endswith(".vtk") for a in r["arquivos"]), r["arquivos"])

    def test_saida_e_capturada(self):
        r = self._rodar(PROGRAMA_OK)
        self.assertEqual(r["status"], "ok")
        self.assertIn("ola", r["saida"])

    def test_codigo_de_saida_diferente_de_zero(self):
        r = self._rodar('#include <cstdlib>\nint main() { return 3; }')
        self.assertEqual(r["status"], "erro_execucao")
        self.assertEqual(r["codigo_saida"], 3)

    def test_crash(self):
        r = self._rodar('int main() { int *p = nullptr; *p = 1; return 0; }')
        self.assertEqual(r["status"], "crash")

    def test_timeout(self):
        r = self._rodar('int main() { volatile int x = 0; while (true) { x++; } }', timeout=2)
        self.assertEqual(r["status"], "timeout")

    def test_erro_de_link(self):
        r = self._rodar('void naoDefinida();\nint main() { naoDefinida(); return 0; }')
        self.assertEqual(r["status"], "erro_build")
        self.assertTrue(r["erros"])


@precisa_neopz
@unittest.skipUnless(shutil.which("cmake"), "cmake não encontrado")
class TestCMakeDeVerdade(unittest.TestCase):
    def test_cmakelists_gerado_compila_e_roda_uma_receita(self):
        prefix = pipeline._neopz_prefix()
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "CMakeLists.txt").write_text(execucao._gerar_cmakelists("receita"))
            shutil.copy(RAIZ / "reference_solutions/task_03_poisson2d/poisson.cpp", Path(tmp) / "main.cpp")
            build = Path(tmp) / "build"
            gen = (["-G", "MinGW Makefiles"]
                   if os.name == "nt" and shutil.which("mingw32-make") and not shutil.which("ninja")
                   else [])
            compilador = Path(pipeline._compilador_disponivel()).as_posix()
            for cmd in (["cmake", "-S", tmp, "-B", str(build), *gen,
                         f"-DNeoPZ_DIR={prefix.as_posix()}/lib/cmake/neopz",
                         f"-DCMAKE_CXX_COMPILER={compilador}"],
                        ["cmake", "--build", str(build)]):
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
                self.assertEqual(proc.returncode, 0, proc.stdout[-2000:] + proc.stderr[-2000:])
            binario = build / ("receita.exe" if os.name == "nt" else "receita")
            # mesmo ambiente do pipeline: no Windows as DLLs do toolchain que
            # compilou vêm antes das do Git (senão 0xC0000005)
            env = execucao._env_execucao(compilador, execucao._biblioteca_pz(prefix))
            proc = subprocess.run([str(binario)], cwd=tmp, capture_output=True, timeout=120, env=env)
            self.assertEqual(proc.returncode, 0)


class TestExecucaoNoPipeline(unittest.TestCase):
    RESPOSTA = bloco(PROGRAMA_OK)
    COMPILOU = {"status": "ok", "erros": [], "ignorados": 0}

    def _verificar(self, ligada):
        env = {"EXECUTAR_CODIGO": "1"} if ligada else {}
        with patch.dict(os.environ, env, clear=False), \
             patch.object(pipeline, "_compilar_codigo", return_value=self.COMPILOU), \
             patch.object(pipeline, "_executar_codigo",
                          return_value={"status": "ok", "saida": "ola", "arquivos": []}) as executar, \
             redirect_stdout(io.StringIO()):
            if not ligada:
                os.environ.pop("EXECUTAR_CODIGO", None)
            v = pipeline._verificar_resposta(
                self.RESPOSTA, whitelist=set(), headers_whitelist=set(), methods_whitelist=set(),
                class_header_index={}, class_methods_index={}, collisions={}, renames={},
                legacy_classes=set(), destinos=set())
        return v, executar

    def test_desligada_por_padrao(self):
        v, executar = self._verificar(ligada=False)
        executar.assert_not_called()
        self.assertEqual(v["execucao"]["status"], "nao_executada")

    def test_ligada_executa_depois_de_compilar(self):
        v, executar = self._verificar(ligada=True)
        executar.assert_called_once()
        self.assertEqual(v["execucao"]["status"], "ok")

    def test_resultado_traz_cmake_para_programa_completo(self):
        v, _ = self._verificar(ligada=False)
        self.assertIn("find_package(NeoPZ REQUIRED)", v["cmake"])


SAIDA_DEBUGSTOP = ("Incompatible matrix type in void TPZCompMesh::Foo()\n\n\n"
                   "Your chance to put a breakpoint at /Users/x/build/neopz/Mesh/pzcmesh.cpp:495\n"
                   "libc++abi: terminating due to uncaught exception of type std::bad_exception")


class TestDiagnosticoDeExecucao(unittest.TestCase):
    def test_debugstop_aponta_o_trecho_do_fonte_do_neopz(self):
        with tempfile.TemporaryDirectory() as tmp:
            fonte = Path(tmp) / "neopz" / "Mesh" / "pzcmesh.cpp"
            fonte.parent.mkdir(parents=True)
            fonte.write_text("\n".join(f"linha {i}" for i in range(1, 600)))
            with patch.object(execucao, "_RAIZ_FONTE_NEOPZ", Path(tmp) / "neopz"):
                texto = execucao._descrever_falha_execucao(
                    {"status": "crash", "sinal": "SIGABRT", "saida": SAIDA_DEBUGSTOP})
        self.assertIn("SIGABRT", texto)
        self.assertIn("Incompatible matrix type", texto)
        self.assertIn("Mesh/pzcmesh.cpp:495", texto)
        self.assertIn("linha 495", texto)
        self.assertIn("linha 490", texto)

    def test_debugstop_com_fonte_existente_fora_do_repo_nao_quebra_relative_to(self):
        with tempfile.TemporaryDirectory() as tmp1, tempfile.TemporaryDirectory() as tmp2:
            externo = Path(tmp1) / "neopz-src" / "Mesh" / "pzgnode.cpp"
            interno = Path(tmp2) / "neopz" / "Mesh" / "pzgnode.cpp"
            externo.parent.mkdir(parents=True)
            interno.parent.mkdir(parents=True)
            externo.write_text("\n".join(f"ext {i}" for i in range(1, 30)))
            interno.write_text("\n".join(f"int {i}" for i in range(1, 30)))
            with patch.object(execucao, "_RAIZ_FONTE_NEOPZ", Path(tmp2) / "neopz"):
                rel, trecho = execucao._trecho_fonte_neopz(str(externo), 10)
            self.assertEqual(Path(rel).as_posix(), "Mesh/pzgnode.cpp")
            self.assertIn("int 10", trecho)

    def test_sem_debugstop_usa_so_a_saida(self):
        texto = execucao._descrever_falha_execucao(
            {"status": "erro_execucao", "codigo_saida": 3, "saida": "deu ruim"})
        self.assertIn("exit code 3", texto)
        self.assertIn("deu ruim", texto)

    def test_execucao_ok_nao_e_falha(self):
        self.assertEqual(execucao._descrever_falha_execucao({"status": "ok"}), "")
        self.assertEqual(execucao._descrever_falha_execucao({"status": "nao_executada"}), "")


class _LLMSequencia:
    def __init__(self, *respostas):
        self.respostas, self.prompts = list(respostas), []

    def stream(self, prompt):
        self.prompts.append(prompt)
        yield self.respostas[min(len(self.prompts) - 1, len(self.respostas) - 1)]


class _DBVazio:
    def max_marginal_relevance_search(self, *a, **kw):
        return []

    def similarity_search(self, *a, **kw):
        return []


class TestRetryPorFalhaDeExecucao(unittest.TestCase):
    CRASH = {"status": "crash", "sinal": "SIGABRT", "saida": "Incompatible matrix type", "arquivos": []}
    OK = {"status": "ok", "saida": "", "arquivos": [], "tempo_s": 0.1, "codigo_saida": 0}
    COMPILOU = {"status": "ok", "erros": [], "ignorados": 0}

    def _gerar(self, llm, execucoes, compilacoes=None):
        db = _DBVazio()
        with patch.dict(os.environ, {"EXECUTAR_CODIGO": "1"}), \
             patch.object(pipeline, "_compilar_codigo", side_effect=compilacoes or [self.COMPILOU] * 3), \
             patch.object(pipeline, "_executar_codigo", side_effect=execucoes), \
             patch.object(pipeline, "validar_semantica", return_value=[]), \
             patch.object(pipeline.time, "sleep"), \
             redirect_stdout(io.StringIO()):
            return pipeline.gerar_codigo("programa", llm=llm, headers_db=db, examples_db=db,
                                         whitelist=set(), headers_whitelist=set(),
                                         system_base="sistema")

    def test_crash_reprova_e_dispara_retry_com_o_erro(self):
        llm = _LLMSequencia(bloco(PROGRAMA_OK))
        r = self._gerar(llm, [self.CRASH, self.OK])
        self.assertTrue(r["valido"])
        self.assertEqual(r["tentativas"], 2)
        self.assertNotIn("FAILED AT RUNTIME", llm.prompts[0])
        self.assertIn("FAILED AT RUNTIME", llm.prompts[1])
        self.assertIn("Incompatible matrix type", llm.prompts[1])

    def test_todas_quebrando_devolve_resposta_invalida_com_a_execucao(self):
        llm = _LLMSequencia(bloco(PROGRAMA_OK))
        r = self._gerar(llm, [self.CRASH] * 3)
        self.assertFalse(r["valido"])
        self.assertEqual(r["execucao"]["status"], "crash")

    def test_melhor_tentativa_prefere_a_que_compilou(self):
        erro_gpp = {"status": "erros", "erros": ["'x' has no member named 'y'"], "ignorados": 0}
        llm = _LLMSequencia(bloco(PROGRAMA_OK.replace("ola", "um")), bloco(PROGRAMA_OK.replace("ola", "dois")),
                            bloco(PROGRAMA_OK.replace("ola", "tres")))
        r = self._gerar(llm, [self.CRASH], compilacoes=[erro_gpp, self.COMPILOU, erro_gpp])
        self.assertFalse(r["valido"])
        self.assertIn("dois", r["resposta"])
        self.assertEqual(r["compilacao"]["status"], "ok")


def _vtk(pontos, campos):
    linhas = ["# vtk DataFile Version 3.0", "Arquivo gerado por PZ", "ASCII", "",
              "DATASET UNSTRUCTURED_GRID", f"POINT_DATA {pontos}"]
    for nome, (tipo, valores) in campos.items():
        linhas += [f"{tipo} {nome} float"] + (["LOOKUP_TABLE default"] if tipo == "SCALARS" else [])
        linhas += [" ".join(str(v) for v in valores)]
    return "\n".join(linhas) + "\n"


class TestChecagemDoResultado(unittest.TestCase):
    def _checar(self, conteudo, codigo='an.PostProcess(1, 2);'):
        with tempfile.TemporaryDirectory() as tmp:
            if conteudo is not None:
                (Path(tmp) / "saida.vtk").write_text(conteudo)
            return execucao._checar_resultado(codigo, execucao._analisar_vtks(Path(tmp)))

    def test_leitura_do_vtk(self):
        with tempfile.TemporaryDirectory() as tmp:
            arq = Path(tmp) / "a.vtk"
            arq.write_text(_vtk(2, {"S": ("SCALARS", [0.5, -2]), "U": ("VECTORS", [1, 0, 0, 3, 0, 0])}))
            info = execucao._ler_vtk(arq)
        self.assertEqual(info["pontos"], 2)
        self.assertEqual(info["campos"]["S"]["max_abs"], 2.0)
        self.assertEqual(info["campos"]["U"]["max_abs"], 3.0)

    def test_campo_zerado_com_outro_nao_zerado_e_inconsistente(self):
        problemas = self._checar(_vtk(2, {"SigmaX": ("SCALARS", [0, 0]),
                                          "Displacement": ("VECTORS", [1, 0, 0, 2, 0, 0])}))
        self.assertEqual(len(problemas), 1)
        self.assertIn("SigmaX", problemas[0])

    def test_tudo_zero_pode_ser_solucao_correta(self):
        self.assertEqual(self._checar(_vtk(2, {"Solution": ("SCALARS", [0, 0]),
                                               "Derivative": ("VECTORS", [0] * 6)})), [])

    def test_nan_e_sempre_problema(self):
        problemas = self._checar(_vtk(2, {"Solution": ("SCALARS", ["nan", 1.0])}))
        self.assertTrue(any("NaN" in p for p in problemas))

    def test_malha_vazia(self):
        problemas = self._checar(_vtk(0, {}))
        self.assertTrue(any("0 points" in p for p in problemas))

    def test_vtk_pedido_e_nao_gravado(self):
        self.assertTrue(self._checar(None))
        self.assertEqual(self._checar(None, codigo="int x = 1;"), [])

    def test_vtk_apenas_em_include_ou_comentario_nao_exige_arquivo(self):
        codigo = (
            '#include "TPZVTKGenerator.h" // TPZVTKGenerator\n'
            '/* Do not call PostProcess here */\n'
            'int main() { return 0; }\n'
        )
        self.assertEqual(self._checar(None, codigo=codigo), [])

    def test_falha_ambiente_arquivo_ausente_nao_dispara_retry(self):
        exec_amb = {
            "status": "falha_ambiente",
            "sinal": "SIGABRT",
            "saida": "Couldn't open the file square.msh",
            "arquivos": [],
        }
        self.assertFalse(execucao._execucao_falhou(exec_amb))
        self.assertEqual(execucao._descrever_falha_execucao(exec_amb), "")

    def test_preparar_arquivos_entrada_copia_msh(self):
        with tempfile.TemporaryDirectory() as tmp:
            pasta = Path(tmp)
            copiados = execucao._preparar_arquivos_entrada('ReadGmsh("square.msh");', pasta)
            self.assertIn("square.msh", copiados)
            self.assertTrue((pasta / "square.msh").exists())

    def test_resultado_normal_passa(self):
        self.assertEqual(self._checar(_vtk(2, {"Solution": ("SCALARS", [0.1, 0.2]),
                                               "Derivative": ("VECTORS", [1, 0, 0, 1, 0, 0])})), [])

    def test_vtk_geometrico_cell_data_nao_gera_falso_positivo_nem_mascara_solucao(self):
        gmesh_vtk = (
            "# vtk DataFile Version 3.0\nGeoMesh\nASCII\nDATASET UNSTRUCTURED_GRID\n"
            "POINTS 4 float\n0 0 0\n1 0 0\n1 1 0\n0 1 0\n"
            "CELL_DATA 1\nSCALARS MaterialId int 1\nLOOKUP_TABLE default\n1\n"
            "SCALARS HasSubElement int 1\nLOOKUP_TABLE default\n0\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "gmesh.vtk").write_text(gmesh_vtk)
            # Quando o código só exporta PrintGMeshVTK (sem TPZVTKGenerator), passa:
            self.assertEqual(
                execucao._checar_resultado('TPZVTKGeoMesh::PrintGMeshVTK(gmesh, out);',
                                           execucao._analisar_vtks(Path(tmp))),
                [],
            )
            # Quando o código também chama TPZVTKGenerator mas nenhum VTK de solução
            # (POINT_DATA) foi gravado, falha em vez de ser mascarado por gmesh.vtk:
            problemas = execucao._checar_resultado(
                'TPZVTKGeoMesh::PrintGMeshVTK(gmesh, out); TPZVTKGenerator vtk(cmesh, f, "p", 1); vtk.Do();',
                execucao._analisar_vtks(Path(tmp)),
            )
            self.assertTrue(problemas)
            # Quando o VTK de solução também está presente, ambos passam juntos:
            (Path(tmp) / "sol.0.vtk").write_text(
                _vtk(2, {"Solution": ("SCALARS", [0.1, 0.2]),
                         "Derivative": ("VECTORS", [1, 0, 0, 1, 0, 0])})
            )
            self.assertEqual(
                execucao._checar_resultado(
                    'TPZVTKGeoMesh::PrintGMeshVTK(gmesh, out); TPZVTKGenerator vtk(cmesh, f, "p", 1); vtk.Do();',
                    execucao._analisar_vtks(Path(tmp)),
                ),
                [],
            )


@precisa_neopz
class TestResultadoDeVerdade(unittest.TestCase):
    def test_set_elasticity_grava_tensoes_zeradas_e_e_pego(self):
        receita = (RAIZ / "reference_solutions/task_04_elasticidade2d/elasticidade.cpp").read_text()
        curto = receita.replace(
            "auto *mat = new TPZElasticity2D(EDomain, E, nu, fx, fy, planeStress);",
            "auto *mat = new TPZElasticity2D(EDomain); mat->SetElasticity(E, nu); "
            "mat->SetBodyForce(fx, fy);")
        self.assertNotEqual(curto, receita)
        r = execucao._executar_codigo(bloco(curto))
        self.assertEqual(r["status"], "resultado_inconsistente", r)
        self.assertTrue(any("SigmaX" in p or "NaN" in p for p in r["problemas_resultado"]), r)
        self.assertTrue("SigmaX" in execucao._descrever_falha_execucao(r)
                        or "NaN" in execucao._descrever_falha_execucao(r))

    def test_sem_autobuild_e_pego(self):
        receita = (RAIZ / "reference_solutions/task_03_poisson2d/poisson.cpp").read_text()
        sem = "\n".join(l for l in receita.splitlines() if "AutoBuild" not in l)
        r = execucao._executar_codigo(bloco(sem))
        self.assertEqual(r["status"], "resultado_inconsistente", r)


if __name__ == "__main__":
    unittest.main()
