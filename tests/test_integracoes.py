"""
Integração com bibliotecas parceiras (pipeline/integracoes.py): Gmsh API,
nlohmann::json, Eigen3, Catch2, METIS — e os recursos opcionais do NeoPZ
(PZ_USING_LAPACK/METIS/MKL/MUMPS) e a linkagem transitiva do libpz.

Os testes de compilação/execução real pulam quando o NeoPZ ou a biblioteca
parceira não estão instalados.

Rodar:  python3 -m unittest tests.test_integracoes -v
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pipeline
from pipeline import integracoes as I
from pipeline.compilation import _montar_tu
from pipeline.correction import _corrigir_includes_automaticamente
from pipeline.execucao import _preparar_arquivos_entrada
from pipeline.semantic_check import validar_semantica
from pipeline.validation import _validar_includes

RAIZ = Path(__file__).resolve().parent.parent
RECEITAS = RAIZ / "reference_solutions"
TEM_NEOPZ = (pipeline._neopz_prefix() is not None
             and pipeline._compilador_disponivel() is not None)
precisa_neopz = unittest.skipUnless(TEM_NEOPZ, "sem instalação do NeoPZ/compilador")


def receitas_novas(padrao: str):
    """Receitas das integrações (task_16..19) e dos padrões LabMeC (task_20..23)."""
    return sorted(p for p in RECEITAS.glob(f"task_*/{padrao}")
                  if 16 <= int(p.parent.name.split("_")[1]) <= 23)


def bloco(codigo: str) -> str:
    return f"```cpp\n{codigo}\n```\n"


def _instalada(nome: str) -> bool:
    return I.localizar(I._POR_NOME[nome], pipeline._compilador_disponivel()) is not None


# ── Fixture: NeoPZTargets.cmake de um libpz ESTÁTICO (como no MSYS2) ──────────
ALVOS_ESTATICO = r'''
add_library(NeoPZ::pz STATIC IMPORTED)

set_target_properties(NeoPZ::pz PROPERTIES
  INTERFACE_COMPILE_DEFINITIONS "\$<\$<CONFIG:RELEASE>:PZNODEBUG>;PZ_USING_METIS;PZ_USING_LAPACK"
  INTERFACE_INCLUDE_DIRECTORIES "${_IMPORT_PREFIX}/pz/include/Util"
  INTERFACE_LINK_LIBRARIES "\$<LINK_ONLY:OpenMP::OpenMP_CXX>;\$<LINK_ONLY:{metis}>;\$<LINK_ONLY:gfortran>;\$<LINK_ONLY:-lm>;\$<LINK_ONLY:MUMPS::MUMPS>;\$<LINK_ONLY:\$<\$<CONFIG:DEBUG>:foo>>"
)
'''


def _prefixo_falso(tmp: Path, texto: str) -> Path:
    alvo = tmp / "lib" / "cmake" / "neopz"
    alvo.mkdir(parents=True)
    (alvo / "NeoPZTargets.cmake").write_text(texto, encoding="utf-8")
    return tmp


class TestDeteccao(unittest.TestCase):
    def test_headers_parceiros_reconhecidos(self):
        for inc, nome in [("gmsh.h", "gmsh"), ("nlohmann/json.hpp", "nlohmann_json"),
                          ("json.hpp", "nlohmann_json"), ("Eigen/Dense", "eigen3"),
                          ("Eigen/Sparse", "eigen3"), ("unsupported/Eigen/MatrixFunctions", "eigen3"),
                          ("catch2/catch_test_macros.hpp", "catch2"), ("catch2/catch.hpp", "catch2_v2"),
                          ("catch.hpp", "catch2_v2"), ("metis.h", "metis")]:
            with self.subTest(inc=inc):
                self.assertEqual(I.biblioteca_do_header(inc).nome, nome)

    def test_headers_neopz_e_inventados_nao_sao_parceiros(self):
        for inc in ("pzgmesh.h", "TPZGmshReader.h", "TPZGmshAPI.h", "gmsh_neopz.h",
                    "nlohmann/jsonx.hpp", "Eigen.h", "TPZEigenAnalysis.h"):
            with self.subTest(inc=inc):
                self.assertFalse(I.header_parceiro(inc))

    def test_detectar_bibliotecas_na_ordem_do_registro(self):
        codigo = '#include <Eigen/Dense>\n#include "pzgmesh.h"\n#include <gmsh.h>\n#include <Eigen/Core>'
        self.assertEqual([b.nome for b in I.detectar_bibliotecas(codigo)], ["gmsh", "eigen3"])

    def test_json_hpp_avulso(self):
        self.assertTrue(I.usa_json_hpp_avulso('#include "json.hpp"'))
        self.assertFalse(I.usa_json_hpp_avulso('#include <nlohmann/json.hpp>'))


class TestValidacao(unittest.TestCase):
    WL = {"pzgmesh.h", "TPZGmshReader.h", "pzcmesh.h"}

    def test_include_parceiro_entre_aspas_nao_e_alucinacao(self):
        codigo = '#include "gmsh.h"\n#include "metis.h"\n#include "pzgmesh.h"'
        self.assertEqual(_validar_includes(codigo, self.WL), {})

    def test_header_tpz_inventado_continua_bloqueado(self):
        codigo = '#include "gmsh.h"\n#include "TPZGmshAPI.h"'
        self.assertIn("TPZGmshAPI.h", _validar_includes(codigo, self.WL))

    def test_header_antigo_do_neopz_vira_o_atual(self):
        wl = {"TPZAnalysis.h", "TPZStructMatrix.h", "pzgmesh.h"}
        codigo = '#include "pzanalysis.h"\n#include "pzstrmatrix.h"\n#include "pzgmesh.h"'
        novo, _ = _corrigir_includes_automaticamente(codigo, {}, {}, wl)
        self.assertEqual(novo, '#include "TPZAnalysis.h"\n#include "TPZStructMatrix.h"\n#include "pzgmesh.h"')

    def test_corretor_de_includes_nao_mexe_em_header_parceiro(self):
        codigo = '#include "gmsh.h"\n#include <nlohmann/json.hpp>\n#include "Pzgmesh.h"'
        novo, correcoes = _corrigir_includes_automaticamente(codigo, {}, {}, self.WL)
        self.assertIn('#include "gmsh.h"', novo)
        self.assertIn('#include "pzgmesh.h"', novo)
        self.assertEqual(len(correcoes), 1)

    def test_include_faltando_nao_entra_depois_de_bloco_python(self):
        # o ``` que FECHA um bloco python era tomado como abertura de bloco
        # C++ e o #include caía no meio da prosa (resposta pyvista_vtk)
        idx = {"TPZVTKGenerator": "Post/TPZVTKGenerator.h"}
        wl = {"TPZVTKGenerator.h"}
        py = ('```python\n# written by TPZVTKGenerator\nmesh = pv.read("a.vtk")\n```\n'
              "Notes on TPZVTKGenerator.\n")
        novo, correcoes = _corrigir_includes_automaticamente(py, idx, {}, wl)
        self.assertEqual((novo, correcoes), (py, []))
        cpp = py + '\n```cpp\nTPZVTKGenerator vtk(cmesh, f, "a", 1);\n```\n'
        novo, _ = _corrigir_includes_automaticamente(cpp, idx, {}, wl)
        self.assertIn('```cpp\n#include "TPZVTKGenerator.h"\nTPZVTKGenerator', novo)


class TestRecursosNeoPZ(unittest.TestCase):
    def test_linkagem_transitiva_de_libpz_estatico(self):
        with tempfile.TemporaryDirectory() as tmp:
            metis = Path(tmp) / "libmetis.a"
            metis.write_bytes(b"")
            prefix = _prefixo_falso(Path(tmp), ALVOS_ESTATICO.replace("{metis}", str(metis)))
            flags = I.flags_link_transitivas(prefix)
            self.assertEqual(flags, ["-fopenmp", str(metis), "-lgfortran", "-lm"])
            self.assertEqual(I.recursos_neopz(prefix), {"lapack", "metis", "omp"})
            self.assertIn("-DPZ_USING_LAPACK", I.definicoes_neopz(prefix))
            self.assertFalse(any("$<" in d for d in I.definicoes_neopz(prefix)))

    def test_caminho_absoluto_inexistente_e_descartado(self):
        with tempfile.TemporaryDirectory() as tmp:
            prefix = _prefixo_falso(Path(tmp), ALVOS_ESTATICO.replace("{metis}", "/nao/existe/libmetis.a"))
            self.assertNotIn("/nao/existe/libmetis.a", I.flags_link_transitivas(prefix))

    def test_recursos_requeridos_respeitam_guarda(self):
        sem_guarda = "TPZLinearAnalysis an(cmesh, RenumType::EMetis);"
        com_guarda = "#ifdef PZ_USING_METIS\n" + sem_guarda + "\n#endif"
        com_elif = "#ifdef PZ_USING_MKL\nx\n#elif defined(PZ_USING_MUMPS)\nTPZSSpStructMatrixMumps<STATE> m(c);\n#endif"
        self.assertEqual(I.recursos_requeridos(sem_guarda), {"metis"})
        self.assertEqual(I.recursos_requeridos(com_guarda), set())
        self.assertEqual(I.recursos_requeridos(com_elif), set())
        self.assertEqual(I.recursos_requeridos("TPZLapackEigenSolver<STATE> e;"), {"lapack"})

    def test_sparse_simetrica_aceita_mkl_ou_eigen(self):
        uso = "TPZSSpStructMatrix<STATE> m(cmesh);"
        self.assertEqual(I.recursos_requeridos(uso), {"mkl|eigen"})
        self.assertEqual(I.recursos_requeridos("#ifdef PZ_USING_EIGEN\n" + uso + "\n#endif"), set())
        self.assertEqual(I.recursos_requeridos("#if defined(PZ_USING_MKL)\n" + uso + "\n#endif"), set())

    def test_sparse_nao_simetrica_so_com_mkl(self):
        # TPZEigenSparseMatrix é simétrica: o Eigen não atende TPZSpStructMatrix
        uso = "TPZSpStructMatrix<STATE> m(cmesh);"
        self.assertEqual(I.recursos_requeridos(uso), {"mkl"})
        self.assertEqual(I.recursos_requeridos("#ifdef PZ_USING_EIGEN\n" + uso + "\n#endif"), {"mkl"})
        self.assertEqual(I.recursos_requeridos("TPZSpStructMatrixMumps<STATE> m(cmesh);"), {"mumps"})

    def test_recursos_faltando_com_alternativas(self):
        with tempfile.TemporaryDirectory() as tmp:
            so_eigen = _prefixo_falso(Path(tmp), ALVOS_ESTATICO.replace("PZ_USING_LAPACK", "PZ_USING_EIGEN"))
            uso = "TPZSSpStructMatrix<STATE> m(cmesh);"
            self.assertEqual(I.recursos_faltando(uso, so_eigen), [])
            self.assertEqual(I.recursos_faltando("TPZSpStructMatrix<STATE> m(cmesh);", so_eigen), ["mkl"])

    def test_receitas_novas_sao_portateis(self):
        # As receitas guardam todo recurso opcional: rodam em qualquer NeoPZ
        for cpp in receitas_novas("*.cpp"):
            with self.subTest(receita=cpp.name):
                self.assertEqual(I.recursos_requeridos(cpp.read_text(encoding="utf-8")), set())


class TestMontagemTU(unittest.TestCase):
    def test_include_condicional_fica_dentro_do_ifdef(self):
        codigo = ('#include "pzcmesh.h"\n#ifdef PZ_USING_MUMPS\n#include "TPZSSpStructMatrixMumps.h"\n'
                  '#endif\nint main() { return 0; }')
        tu = _montar_tu(codigo)
        self.assertLess(tu.index("#ifdef PZ_USING_MUMPS"), tu.index("TPZSSpStructMatrixMumps.h"))
        self.assertLess(tu.index('#include "pzcmesh.h"'), tu.index("#ifdef"))

    def test_bloco_so_de_includes_vai_para_fora_do_main(self):
        # Rodada 4 (eigen_esparso_neopz): o #if/#else de includes ficava no
        # corpo do trecho, dentro do main() gerado, e o g++ acusava
        # 'TPZSkylineStructMatrix' was not declared num codigo correto.
        codigo = ('#if defined(PZ_USING_EIGEN)\n#include "TPZSSpStructMatrix.h"\n#else\n'
                  '#include "pzskylstrmatrix.h"\n#endif\n#include "pzstepsolver.h"\n\n'
                  '#if defined(PZ_USING_EIGEN)\n    TPZSSpStructMatrix<STATE> strmat(cmesh);\n'
                  '#else\n    TPZSkylineStructMatrix<STATE> strmat(cmesh);\n#endif\n'
                  'strmat.SetNumThreads(4);')
        tu = _montar_tu(codigo)
        self.assertLess(tu.index('#include "pzskylstrmatrix.h"'), tu.index("int main"))
        self.assertLess(tu.index("int main"), tu.index("TPZSkylineStructMatrix<STATE> strmat"))
        self.assertEqual(tu.count("#if defined(PZ_USING_EIGEN)"), 2)


class TestBlocosCercados(unittest.TestCase):
    def test_bloco_cmake_antes_do_cpp_nao_vira_codigo(self):
        # A cerca de FECHAMENTO de um ```cmake era lida como abertura de um
        # bloco C++ sem linguagem: a prosa seguinte virava "código".
        from pipeline.compilation import _extrair_blocos_codigo, _programa_completo
        resp = ("Build:\n\n```cmake\nfind_package(Eigen3)\n```\n\nThen the code:\n\n"
                "```cpp\nint main() { return 0; }\n```\n\n```python\nimport pyvista\n```\n")
        self.assertEqual(_extrair_blocos_codigo(resp), "int main() { return 0; }")
        self.assertTrue(_programa_completo(resp))


class TestCMakeLists(unittest.TestCase):
    def test_sem_parceiras_so_neopz(self):
        cm = I.gerar_cmakelists("app", '#include "pzgmesh.h"\nint main(){}')
        self.assertIn("find_package(NeoPZ REQUIRED)", cm)
        self.assertIn("target_link_libraries(app PRIVATE NeoPZ::pz)", cm)
        self.assertNotIn("Eigen3", cm)

    def test_todas_as_parceiras(self):
        codigo = "#include <gmsh.h>\n#include <nlohmann/json.hpp>\n#include <Eigen/Dense>\n#include <metis.h>"
        cm = I.gerar_cmakelists("app", codigo)
        for trecho in ("find_path(GMSH_INCLUDE_DIR gmsh.h)", "find_package(nlohmann_json 3 REQUIRED)",
                       "find_package(Eigen3 REQUIRED NO_MODULE)", "find_library(METIS_LIBRARY",
                       "NeoPZ::pz ${GMSH_LIBRARY} nlohmann_json::nlohmann_json Eigen3::Eigen ${METIS_LIBRARY}",
                       "${GMSH_INCLUDE_DIR}", "if(WIN32)"):
            with self.subTest(trecho=trecho):
                self.assertIn(trecho, cm)

    def test_eigen_sem_versao_minima(self):
        # Eigen 5 (MSYS2) recusa find_package(Eigen3 3.3 ...)
        self.assertNotIn("Eigen3 3", I.gerar_cmakelists("app", "#include <Eigen/Dense>"))

    def test_libpz_estatico_procura_openmp(self):
        cm = I.gerar_cmakelists("app", "")
        self.assertIn('if(_pz_deps MATCHES "OpenMP::")', cm)

    def test_json_hpp_avulso_expoe_pasta_nlohmann(self):
        cm = I.gerar_cmakelists("app", '#include "json.hpp"')
        self.assertIn("${_d}/nlohmann", cm)

    def test_instrucoes_usam_cmakelists_com_parceiras(self):
        resp = bloco("#include <Eigen/Dense>\nint main() { return 0; }")
        self.assertIn("Eigen3::Eigen", pipeline._instrucoes_cmake(resp))


class TestArquivosDeEntrada(unittest.TestCase):
    def test_json_citado_recebe_amostra(self):
        with tempfile.TemporaryDirectory() as tmp:
            copiados = _preparar_arquivos_entrada('std::ifstream in("dados_entrada.json");', Path(tmp))
            self.assertIn("dados_entrada.json", copiados)
            self.assertIn("problem.json", copiados)
            self.assertIn('"boundaries"', (Path(tmp) / "dados_entrada.json").read_text())


class TestRegrasSemanticas(unittest.TestCase):
    def _avisos(self, codigo):
        return " | ".join(validar_semantica(bloco(codigo), "Write the code"))

    def test_gmsh_sem_synchronize_e_sem_grupo_fisico(self):
        av = self._avisos("#include <gmsh.h>\nint main(){ gmsh::initialize();\n"
                          "gmsh::model::geo::addPoint(0,0,0);\ngmsh::model::mesh::generate(2); }")
        self.assertIn("synchronize", av)
        self.assertIn("physical groups", av)

    def test_gmsh_initialize_nao_dispara_em_funcao_de_conversao(self):
        # Rodada 9 (t_gmsh_memoria, sem_wrapper_gmsh): a funcao so le a malha
        # ja gerada; a sessao do Gmsh e aberta por quem chama.
        cod = ("#include <gmsh.h>\n#include \"pzgmesh.h\"\n"
               "TPZGeoMesh *GMeshFromGmsh() {\n"
               "  std::vector<std::size_t> tags; std::vector<double> xyz, par;\n"
               "  gmsh::model::mesh::getNodes(tags, xyz, par);\n"
               "  gmsh::vectorpair groups; gmsh::model::getPhysicalGroups(groups);\n"
               "  return new TPZGeoMesh; }")
        self.assertNotIn("initialize", self._avisos(cod))

    def test_gmsh_initialize_continua_avisando_quem_abre_a_sessao(self):
        cria = ("#include <gmsh.h>\nint main(){ gmsh::model::add(\"sq\");\n"
                "gmsh::model::geo::addPoint(0,0,0);\ngmsh::model::geo::synchronize();\n"
                "gmsh::model::addPhysicalGroup(2,{1});\ngmsh::model::mesh::generate(2); }")
        self.assertIn("initialize", self._avisos(cria))
        le = "#include <gmsh.h>\nint main(){ gmsh::open(\"a.msh\"); gmsh::model::getDimension(); }"
        self.assertIn("initialize", self._avisos(le))
        so_main = ("#include <gmsh.h>\nint main(){ std::vector<int> t;\n"
                   "gmsh::model::getPhysicalGroups(t); }")
        self.assertIn("initialize", self._avisos(so_main))
        certo = "#include <gmsh.h>\nint main(){ gmsh::initialize(); gmsh::open(\"a.msh\"); gmsh::finalize(); }"
        self.assertNotIn("initialize", self._avisos(certo))

    def test_pardiso_so_com_matriz_esparsa(self):
        pergunta = "Write a snippet that uses Pardiso (MKL) as the sparse direct solver"
        errado = ("#ifdef PZ_USING_MKL\nTPZSkylineStructMatrix<STATE> strmat(cmesh);\n#endif\n"
                  "TPZStepSolver<STATE> s; s.SetDirect(ELDLt); an.SetSolver(s);")
        self.assertIn("structural matrix", " | ".join(validar_semantica(bloco(errado), pergunta)))
        certo = ("#ifdef PZ_USING_MKL\nTPZSSpStructMatrix<STATE> strmat(cmesh);\n#else\n"
                 "TPZSkylineStructMatrix<STATE> strmat(cmesh);\n#endif\n"
                 "TPZStepSolver<STATE> s; s.SetDirect(ELDLt); an.SetSolver(s);")
        self.assertEqual(validar_semantica(bloco(certo), pergunta), [])
        # Sem falar de Pardiso/MKL/MUMPS na pergunta, skyline + SetDirect e normal
        self.assertEqual(validar_semantica(bloco(errado), "Write the code"), [])

    def test_lapack_sobrecargas_publicas_nao_avisam(self):
        base = ("TPZLapackEigenSolver<STATE> eig; eig.SetMatrixA(new TPZFMatrix<STATE>(K));\n"
                "TPZVec<CSTATE> w; TPZFMatrix<CSTATE> v;\n")
        for chamada in ("eig.SolveGeneralisedEigenProblem(w, v);",
                        "eig.SolveEigenProblem(w, v);", "eig.SolveEigenProblem(w);"):
            self.assertNotIn("protected", self._avisos(base + chamada), chamada)
        for chamada in ("eig.SolveGeneralisedEigenProblem(K, M, w);",
                        "eig.SolveGeneralisedEigenProblem(K, M, w, v);",
                        "eig.SolveEigenProblem(K, w, v);", "eig.SolveEigenProblem(K, w);"):
            self.assertIn("protected", self._avisos(base + chamada), chamada)

    def test_multifisica_so_avisa_quem_monta_a_malha(self):
        so_material = ('#include "TPZMultiphysicsCompMesh.h"\n#include "TPZNullMaterialCS.h"\n'
                       "void Insere(TPZMultiphysicsCompMesh *cmesh) {\n"
                       "  cmesh->InsertMaterialObject(new TPZNullMaterialCS<STATE>(3, 1, 1)); }")
        self.assertNotIn("BuildMultiphysicsSpace", self._avisos(so_material))
        monta_errado = ("auto *cmesh = new TPZMultiphysicsCompMesh(gmesh);\n"
                        "cmesh->InsertMaterialObject(mat);\ncmesh->AutoBuild();")
        self.assertIn("BuildMultiphysicsSpace", self._avisos(monta_errado))
        darcy_autobuild = "auto *mat = new TPZMixedDarcyFlow(1, 2);\ncmesh->AutoBuild();"
        self.assertIn("BuildMultiphysicsSpace", self._avisos(darcy_autobuild))
        certo = ("auto *cmesh = new TPZMultiphysicsCompMesh(gmesh);\n"
                 "cmesh->BuildMultiphysicsSpace(active, meshvec);")
        self.assertNotIn("BuildMultiphysicsSpace", self._avisos(certo))

    def test_ordem_dos_contornos_do_grid(self):
        # CreateGeoMeshOnGrid: baixo, direita, cima, esquerda
        grid = "TPZGeoMeshTools::CreateGeoMeshOnGrid(2, minX, maxX, matIds, nDivs, t, true);\n"
        errada = grid + "const TPZManVector<int, 5> matIds = {EDomain, EBCLeft, EBCRight, EBCBottom, EBCTop};"
        certa = grid + "const TPZManVector<int, 5> matIds = {EDomain, EBCBottom, EBCRight, EBCTop, EBCLeft};"
        neutra = grid + ("enum EMatid { ENone, EDomain, EPressureLeft, EPressureRight, ENoFlow };\n"
                         "const TPZManVector<int, 5> matIds = {EDomain, EBC, EBC, EBC, EBC};")
        aviso = "bottom (y = min)"
        self.assertTrue(any(aviso in a for a in validar_semantica(errada)))
        self.assertFalse(any(aviso in a for a in validar_semantica(certa)))
        self.assertFalse(any(aviso in a for a in validar_semantica(neutra)))

    def test_lapack_so_com_matriz_densa(self):
        aviso = "accepts only a dense TPZFMatrix"
        cabeca = "TPZLapackEigenSolver<STATE> solver;\n"
        errado = cabeca + ("TPZEigenAnalysis an(cmesh);\n"
                           "TPZSkylineStructMatrix<STATE> strmat(cmesh);\n"
                           "an.SetStructuralMatrix(strmat);\nan.SetSolver(solver);")
        errado_ordem = cabeca + ("TPZSSpStructMatrix<STATE> sp(cmesh);\n"
                                 "TPZEigenAnalysis *an = new TPZEigenAnalysis(cmesh);\n"
                                 "an->SetStructuralMatrix(sp);")
        certo = cabeca + ("TPZEigenAnalysis an(cmesh);\n"
                          "TPZFStructMatrix<STATE> strmat(cmesh);\nan.SetStructuralMatrix(strmat);")
        # skyline num TPZLinearAnalysis separado, densa no problema de autovalor
        misto = cabeca + ("TPZLinearAnalysis lin(cmesh);\n"
                          "TPZSkylineStructMatrix<STATE> sky(cmesh);\nlin.SetStructuralMatrix(sky);\n"
                          "TPZEigenAnalysis an(cmesh);\n"
                          "TPZFStructMatrix<STATE> dense(cmesh);\nan.SetStructuralMatrix(dense);")
        self.assertTrue(any(aviso in a for a in validar_semantica(errado)))
        self.assertTrue(any(aviso in a for a in validar_semantica(errado_ordem)))
        self.assertFalse(any(aviso in a for a in validar_semantica(certo)))
        self.assertFalse(any(aviso in a for a in validar_semantica(misto)))

    def test_grid_com_dimensao_1(self):
        nome = "CreateGeoMesh1D"
        errado = "constexpr int dim{1};\nreturn TPZGeoMeshTools::CreateGeoMeshOnGrid(\n    dim, minX, maxX, matIds, nDivs, t, true);"
        certo = "constexpr int dim{2};\nreturn TPZGeoMeshTools::CreateGeoMeshOnGrid(dim, minX, maxX, matIds, nDivs, t, true);"
        self.assertTrue(any(nome in a for a in validar_semantica(errado)))
        self.assertFalse(any(nome in a for a in validar_semantica(certo)))

    def test_robin_no_poisson(self):
        aviso = "TPZMatPoisson has no Robin condition"
        poisson = "auto *mat = new TPZMatPoisson<STATE>(EDomain, 2);\n"
        errado = poisson + "auto *bnd = mat->CreateBC(mat, ERight, 2, val1, val2);"
        certo = poisson + "auto *bnd = mat->CreateBC(mat, ERight, 1, val1, val2);"
        darcy = "auto *mat = new TPZDarcyFlow(EDomain, 2);\nauto *bnd = mat->CreateBC(mat, ERight, 2, val1, val2);\n// not TPZMatPoisson"
        self.assertTrue(any(aviso in a for a in validar_semantica(errado)))
        for ok in (certo, darcy):
            self.assertFalse(any(aviso in a for a in validar_semantica(ok)))

    def test_ordem_dos_contornos_3d(self):
        aviso = "In 3D, TPZGeoMeshTools::CreateGeoMeshOnGrid"
        grid = "TPZGeoMeshTools::CreateGeoMeshOnGrid(3, minX, maxX, matIds, nDivs, t, true);\n"
        errada = grid + "const TPZManVector<int, 7> matIds = {EDomain, EBottom, ETop, ESide, ESide, ESide, ESide};"
        certa = grid + "const TPZManVector<int, 7> matIds = {EDomain, EBottom, ESide, ESide, ESide, ESide, ETop};"
        neutra = grid + "const TPZManVector<int, 7> matIds = {EDomain, EBC, EBC, EBC, EBC, EBC, EBC};"
        plano = grid + "const TPZManVector<int, 5> matIds = {EDomain, EBottom, ERight, ETop, ELeft};"
        self.assertTrue(any(aviso in a for a in validar_semantica(errada)))
        for ok in (certa, neutra, plano):
            self.assertFalse(any(aviso in a for a in validar_semantica(ok)))

    def test_poisson_sem_setter_de_condutividade(self):
        aviso = "has no SetParameters"
        errado = "auto *mat = new TPZMatPoisson<STATE>(1, 2);\nmat->SetParameters(k, 0.);"
        certo = "auto *mat = new TPZMatPoisson<STATE>(1, 2);\nmat->SetScaleFactor(1.);"
        darcy = "auto *mat = new TPZDarcyFlow(1, 2);\nmat->SetConstantPermeability(k);"
        self.assertTrue(any(aviso in a for a in validar_semantica(errado)))
        self.assertFalse(any(aviso in a for a in validar_semantica(certo)))
        self.assertFalse(any(aviso in a for a in validar_semantica(darcy)))

    def test_setters_inventados_da_elasticidade(self):
        aviso = "no SetYoungModulus"
        errado = ("auto *mat = new TPZElasticity2D(EDomain);\n"
                  "mat->SetYoungModulus(200.);\nmat->SetPoissonRatio(0.3);")
        certo = "auto *mat = new TPZElasticity2D(EDomain, 200., 0.3, 0., -1., 1);"
        outra_classe = "group->SetDensity(2.);"   # TPZSBFemElementGroup::SetDensity existe
        self.assertTrue(any(aviso in a for a in validar_semantica(errado)))
        self.assertFalse(any(aviso in a for a in validar_semantica(certo)))
        self.assertFalse(any(aviso in a for a in validar_semantica(outra_classe)))

    def test_include_do_gmsh_esquecido_e_corrigido(self):
        from pipeline.correction import _incluir_header_gmsh
        resp = ("Program:\n\n```cpp\n#include \"pzgmesh.h\"\n\nint main() {\n"
                "  gmsh::initialize();\n  gmsh::finalize();\n}\n```\n\nThe `gmsh::` calls ...")
        novo, correcoes = _incluir_header_gmsh(resp)
        self.assertEqual(len(correcoes), 1)
        self.assertIn('#include "pzgmesh.h"\n#include <gmsh.h>\n', novo)
        self.assertEqual(_incluir_header_gmsh(novo), (novo, []))
        # so na prosa (sem bloco C++ que use gmsh::): nada a fazer
        prosa = "Call `gmsh::initialize()` first.\n\n```cpp\nint x = 0;\n```"
        self.assertEqual(_incluir_header_gmsh(prosa), (prosa, []))

    def test_json_parse_do_nome_do_arquivo(self):
        av = self._avisos('auto j = nlohmann::json::parse("problem.json");')
        self.assertIn("std::ifstream", av)

    def test_lapack_sobrecarga_protegida(self):
        av = self._avisos("TPZLapackEigenSolver<STATE> e; e.SolveGeneralisedEigenProblem(K, M, w);")
        self.assertIn("protected", av)

    def test_emetis_sem_guarda(self):
        self.assertIn("PZ_USING_METIS", self._avisos("TPZLinearAnalysis an(cmesh, RenumType::EMetis);"))

    def test_tpzlogger_sem_guarda(self):
        av = self._avisos('static TPZLogger logger("app");\nint main(){ LOGPZ_DEBUG(logger, "x"); }')
        self.assertIn("PZ_LOG", av)
        self.assertEqual(self._avisos('#ifdef PZ_LOG\nstatic TPZLogger logger("app");\n#endif\nint main(){}'), "")

    def test_matwithmem_sem_create_functions_com_memoria(self):
        cod = "class M : public TPZMatBase<STATE, TPZMatSingleSpaceT<STATE>, TPZMatWithMem<Mem>> {};\n"
        self.assertIn("WithMem", self._avisos(cod + "int main(){ cmesh->SetAllCreateFunctionsContinuous(); }"))
        self.assertEqual(self._avisos(cod + "int main(){ cmesh->SetAllCreateFunctionsContinuousWithMem(); }"), "")

    def test_macro_using_sem_prefixo_pz(self):
        self.assertIn("PZ_USING_MKL", self._avisos("#ifdef USING_PARDISO\nint x;\n#endif\nint main(){}"))
        self.assertIn("PZ_USING_MKL", self._avisos("#if defined(USING_MKL)\nint x;\n#endif\nint main(){}"))
        self.assertEqual(self._avisos("#ifdef PZ_USING_MKL\nint x;\n#endif\nint main(){}"), "")

    def test_tpzanalyticsolution_abstrata(self):
        self.assertIn("TLaplaceExample1", self._avisos("int main(){ TPZAnalyticSolution exact; }"))
        self.assertIn("TLaplaceExample1", self._avisos("int main(){ auto *e = new TPZAnalyticSolution(); }"))
        self.assertEqual(self._avisos("void f(TPZAnalyticSolution &a);\nint main(){ TLaplaceExample1 exact; }"), "")
        self.assertEqual(self._avisos("void f(const TPZAnalyticSolution *a);\nint main(){}"), "")

    def test_pzlog_dentro_da_guarda(self):
        ruim = '#ifdef PZ_LOG\n#include "pzlog.h"\nstatic TPZLogger logger("app");\n#endif\nint main(){}'
        self.assertIn("UNCONDITIONALLY", self._avisos(ruim))
        bom = '#include "pzlog.h"\n#ifdef PZ_LOG\nstatic TPZLogger logger("app");\n#endif\nint main(){}'
        self.assertEqual(self._avisos(bom), "")

    def test_lapack_autovalores_complexos_e_matrizes_montadas(self):
        ruim = ("int main(){ TPZEigenAnalysis an(cmesh); TPZLapackEigenSolver<STATE> e;\n"
                "an.SetSolver(e); TPZVec<STATE> w; an.EigenSolver().Solve(w); }")
        av = self._avisos(ruim)
        self.assertIn("TPZVec<CSTATE>", av)
        self.assertIn("SetMatrixA", av)
        bom = ("int main(){ TPZLapackEigenSolver<STATE> e; e.SetAsGeneralised(true);\n"
               "e.SetMatrixA(new TPZFMatrix<STATE>(K)); e.SetMatrixB(new TPZFMatrix<STATE>(M));\n"
               "TPZVec<CSTATE> w; e.Solve(w); }")
        self.assertEqual(self._avisos(bom), "")

    def test_receitas_novas_sem_avisos(self):
        for cpp in receitas_novas("*.cpp"):
            with self.subTest(receita=cpp.name):
                self.assertEqual(validar_semantica(bloco(cpp.read_text(encoding="utf-8")), "Write"), [])


class TestValidadorDeMetodos(unittest.TestCase):
    def test_classe_do_usuario_herda_interfaces_do_tpzmatbase(self):
        from pipeline.cpp_parser import find_defined_tpz_classes
        cod = ("class TPZHeat : public TPZMatBase<STATE, TPZMatSingleSpaceT<STATE>,\n"
               "    TPZMatWithMem<Mem>, TPZMatErrorSingleSpace<STATE>> { public: void Foo(); };")
        bases = find_defined_tpz_classes(cod)["TPZHeat"]["bases"]
        self.assertEqual(bases[0], "TPZMatBase")
        self.assertIn("TPZMatWithMem", bases)
        self.assertIn("TPZMatSingleSpaceT", bases)

    def test_seta_dentro_do_argumento_nao_quebra_a_aridade(self):
        from pipeline.cpp_parser import _count_call_args
        cod = "cmesh->InsertMaterialObject(mat->CreateBC(mat, EBC, 0, val1, val2));"
        self.assertEqual(_count_call_args(cod, cod.index("(")), 1)
        cod = "f(a, b->g(1, 2), c)"
        self.assertEqual(_count_call_args(cod, 1), 3)


class TestNegacaoEmProsa(unittest.TestCase):
    def test_classe_negada_junto_com_a_da_pergunta(self):
        from pipeline.validation import _classe_negada_em_prosa
        pergunta = "Does NeoPZ have a class such as TPZGmshAPI that wraps the Gmsh C++ API?"
        resposta = ("NeoPZ does **not** have a class named `TPZGmshAPI`, nor `TPZGmshMesher`. "
                    "Use TPZGmshReader or TPZGeoMeshBuilder.")
        self.assertTrue(_classe_negada_em_prosa("TPZGmshAPI", resposta, pergunta))
        self.assertTrue(_classe_negada_em_prosa("TPZGmshMesher", resposta, pergunta))
        # sem classe na pergunta, classe inventada negada continua alucinação
        self.assertFalse(_classe_negada_em_prosa("TPZGmshMesher", resposta, "How do I mesh with Gmsh?"))
        # em código continua alucinação
        com_codigo = resposta + "\n\n```cpp\nTPZGmshMesher m;\n```\n"
        self.assertFalse(_classe_negada_em_prosa("TPZGmshMesher", com_codigo, pergunta))


class TestExecucaoWindows(unittest.TestCase):
    def test_path_do_compilador_vem_primeiro(self):
        from pipeline import execucao
        with tempfile.TemporaryDirectory() as tmp:
            bin_ = Path(tmp) / "ucrt64" / "bin"
            bin_.mkdir(parents=True)
            gxx = bin_ / "g++.exe"
            gxx.write_text("")
            lib = Path(tmp) / "pz" / "lib"
            lib.mkdir(parents=True)
            with patch.object(execucao.os, "name", "nt"), \
                 patch.dict(execucao.os.environ, {"PATH": "C:/git/mingw64/bin"}, clear=False):
                env = execucao._env_execucao(str(gxx), lib / "libpz.dll")
            primeiras = env["PATH"].split(os.pathsep)[:2]
            self.assertEqual(primeiras, [os.path.realpath(bin_), str(lib)])
            self.assertTrue(env["PATH"].endswith("C:/git/mingw64/bin"))


class TestWiki(unittest.TestCase):
    def test_receitas_espelhadas_na_wiki(self):
        for md in receitas_novas("*-complete-recipe.md"):
            with self.subTest(md=md.name):
                wiki = RAIZ / "wiki_neopz" / "wiki" / "flows" / md.name
                self.assertEqual(md.read_text(encoding="utf-8"), wiki.read_text(encoding="utf-8"))
                cpp = next(md.parent.glob("*.cpp")).read_text(encoding="utf-8")
                self.assertIn(cpp, md.read_text(encoding="utf-8"))


@precisa_neopz
class TestCompilacaoEExecucaoReais(unittest.TestCase):
    RECEITAS_LIB = {
        "task_16_gmsh_api/gmsh_api.cpp": "gmsh",
        "task_17_json_problem_data/json_problem_data.cpp": "nlohmann_json",
        "task_18_metis_lapack_eigen/metis_lapack_eigen.cpp": None,
        "task_19_eigen_interop/eigen_interop.cpp": "eigen3",
        "task_20_multiphysics_material/multiphysics_material.cpp": None,
        "task_21_time_newton_loop/time_newton_loop.cpp": None,
        "task_22_convergence_analytic/convergence_analytic.cpp": None,
        "task_23_refinement_refpattern/refinement_refpattern.cpp": None,
    }

    def test_receitas_compilam_e_rodam(self):
        for rel, lib in self.RECEITAS_LIB.items():
            with self.subTest(receita=rel):
                if lib and not _instalada(lib):
                    self.skipTest(f"{lib} não instalada")
                resp = bloco((RECEITAS / rel).read_text(encoding="utf-8"))
                self.assertEqual(pipeline._compilar_codigo(resp)["status"], "ok")
                ex = pipeline._executar_codigo(resp)
                self.assertEqual(ex["status"], "ok", ex)

    def test_parceira_ausente_vira_indisponivel_e_nao_alucinacao(self):
        falsa = I.BibliotecaParceira(nome="gmsh", rotulo="Gmsh API", includes=I._POR_NOME["gmsh"].includes,
                                     header_teste="gmsh_que_nao_existe.h", libs=("gmsh",),
                                     pacotes=I._POR_NOME["gmsh"].pacotes)
        with patch.object(I, "BIBLIOTECAS", (falsa,) + tuple(b for b in I.BIBLIOTECAS if b.nome != "gmsh")):
            r = pipeline._compilar_codigo(bloco("#include <gmsh.h>\nint main() { gmsh::initialize(); }"))
        self.assertEqual(r["status"], "indisponivel")
        self.assertIn("libgmsh-dev", r["motivo"])

    def test_header_parceiro_inventado_e_erro(self):
        r = pipeline._compilar_codigo(bloco('#include <nlohmann/json_inventado.hpp>\nint main() { return 0; }'))
        self.assertEqual(r["status"], "erros")

    @unittest.skipUnless(shutil.which("cmake"), "cmake não encontrado")
    def test_cmakelists_gerado_configura_e_compila(self):
        if not _instalada("eigen3") or not _instalada("nlohmann_json"):
            self.skipTest("Eigen3/nlohmann_json não instaladas")
        codigo = ("#include <Eigen/Dense>\n#include <nlohmann/json.hpp>\n#include \"pzfmatrix.h\"\n"
                  "int main() { TPZFMatrix<STATE> A(2, 2, 1.);\n"
                  "  Eigen::Map<Eigen::MatrixXd> E(&A(0, 0), 2, 2);\n"
                  "  nlohmann::json j = {{\"sum\", E.sum()}};\n"
                  "  return j[\"sum\"].get<double>() == 4. ? 0 : 1; }")
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "main.cpp").write_text(codigo)
            (Path(tmp) / "CMakeLists.txt").write_text(I.gerar_cmakelists("app", codigo))
            neopz_dir = pipeline._neopz_prefix() / "lib" / "cmake" / "neopz"
            env = {**os.environ, "LC_ALL": "C"}
            # no Windows sem gerador explícito o CMake tenta NMake (MSVC)
            gen = (["-G", "MinGW Makefiles"]
                   if os.name == "nt" and shutil.which("mingw32-make") and not shutil.which("ninja")
                   else [])
            compilador = Path(pipeline._compilador_disponivel()).as_posix()
            cfg = subprocess.run(["cmake", "-S", tmp, "-B", f"{tmp}/b", *gen, f"-DNeoPZ_DIR={neopz_dir}",
                                  f"-DCMAKE_CXX_COMPILER={compilador}"],
                                 capture_output=True, text=True, env=env)
            self.assertEqual(cfg.returncode, 0, cfg.stderr[-2000:])
            bld = subprocess.run(["cmake", "--build", f"{tmp}/b"], capture_output=True, text=True, env=env)
            self.assertEqual(bld.returncode, 0, bld.stdout[-2000:] + bld.stderr[-2000:])
            exe = next(p for p in (Path(tmp) / "b").iterdir() if p.name in ("app", "app.exe"))
            self.assertEqual(subprocess.run([str(exe)]).returncode, 0)


class TestExpansaoDominio(unittest.TestCase):
    def test_calor_puxa_o_poisson(self):
        from pipeline.retrieval import _classes_por_intencao, _expandir_consulta_dominio
        self.assertIn("TPZMatPoisson", _classes_por_intencao("temperatura numa placa aquecida"))
        self.assertIn("Poisson", _expandir_consulta_dominio("a heated plate"))
        # nome de arquivo nao e pedido de calor
        self.assertEqual(_expandir_consulta_dominio("grava heat.0.vtk"), "grava heat.0.vtk")

    def test_intencoes_das_perguntas_pequenas(self):
        from pipeline.retrieval import _classes_por_intencao as c
        self.assertIn("TPZElasticity2D", c("simulate a cantilever beam"))
        self.assertNotIn("TPZMatPoisson", c("E = 200 GPa and Poisson ratio 0.3"))
        self.assertIn("TPZMatPoisson", c("write a Poisson program"))
        self.assertIn("TPZGeoEl", c("print the area of each element"))
        self.assertIn("TPZCompMesh", c("integrate the solution over the domain"))
        self.assertIn("TPZSkylineStructMatrix", c("assemble with several threads"))
        self.assertIn("TPZDarcyFlow", c("a Robin condition on the right edge"))
        self.assertIn("TPZCompMesh", c("solve Helmholtz with complex unknowns"))


if __name__ == "__main__":
    unittest.main()


class TestConjuntosSeparados(unittest.TestCase):
    """Os conjuntos de validação e de reserva só servem se forem inéditos:
    nenhuma pergunta ou nome pode repetir outro conjunto."""

    def test_sem_sobreposicao(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "evals"))
        import eval_integracoes as ev
        from casos_reserva import CASOS_RESERVA
        from casos_validacao import CASOS_VALIDACAO
        from casos_ineditas_2 import CASOS_INEDITAS_2
        from casos_uso_real import CASOS_USO_REAL
        from casos_suposicoes import CASOS_SUPOSICOES
        from casos_integracao_ineditas import CASOS_INTEGRACAO_INEDITAS
        conjuntos = {"integracoes": ev.CASOS, "validacao": CASOS_VALIDACAO, "reserva": CASOS_RESERVA,
                     "ineditas2": CASOS_INEDITAS_2, "uso_real": CASOS_USO_REAL,
                     "suposicoes": CASOS_SUPOSICOES, "integracao_ineditas": CASOS_INTEGRACAO_INEDITAS}
        nomes, perguntas = [], []
        for casos in conjuntos.values():
            nomes += [c["nome"] for c in casos]
            perguntas += [c["pergunta"] for c in casos]
            for caso in casos:
                with self.subTest(caso=caso["nome"]):
                    self.assertTrue(caso["checks"])
        self.assertEqual(len(nomes), len(set(nomes)))
        self.assertEqual(len(perguntas), len(set(perguntas)))

