"""Bibliotecas parceiras do NeoPZ (APIs externas usadas junto com ele).

Centraliza tudo o que o pipeline precisa saber sobre Gmsh, nlohmann::json,
Eigen3, Catch2 e METIS quando aparecem no código gerado:

- reconhecer os ``#include`` delas, para o validador não confundi-los com
  headers inventados do NeoPZ (o bloqueio de ``TPZ*`` falso continua);
- achar os headers/bibliotecas instalados e montar os ``-I``/``-L``/``-l``
  para a compilação e a execução reais;
- ler as dependências transitivas do ``libpz`` (``INTERFACE_LINK_LIBRARIES``
  do ``NeoPZTargets.cmake``: OpenMP, METIS, OpenBLAS/LAPACK, MUMPS...) e os
  recursos opcionais com que o NeoPZ foi compilado (``PZ_USING_*``);
- emitir o ``CMakeLists.txt`` com os ``find_package``/``find_library`` certos,
  igual em Linux, macOS e Windows (MSYS2).
"""
import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class BibliotecaParceira:
    nome: str
    rotulo: str
    includes: tuple            # regex do caminho do #include
    header_teste: str          # header que comprova a instalação
    subdirs: tuple = ()        # subpastas de include (ex.: eigen3)
    libs: tuple = ()           # nomes para -l (vazio = header-only)
    cmake_find: str = ""       # trecho de find_* do CMakeLists
    cmake_link: tuple = ()     # alvos/variáveis passados ao target_link_libraries
    cmake_include: tuple = ()  # variáveis passadas ao target_include_directories
    pacotes: dict = field(default_factory=dict)
    sem_main: bool = False     # o framework fornece o main (Catch2WithMain)


_GMSH_FIND = """\
# Gmsh SDK: no official CMake package; the header and the library are searched
# in the system/MSYS2/Homebrew prefixes (or -DCMAKE_PREFIX_PATH=<gmsh-sdk>)
find_path(GMSH_INCLUDE_DIR gmsh.h)
find_library(GMSH_LIBRARY NAMES gmsh libgmsh gmsh.dll)
if(NOT GMSH_INCLUDE_DIR OR NOT GMSH_LIBRARY)
    message(FATAL_ERROR "Gmsh SDK not found: install it (MSYS2: mingw-w64-ucrt-x86_64-gmsh, "
                        "apt: libgmsh-dev, brew: gmsh) or pass -DCMAKE_PREFIX_PATH=<gmsh-sdk>")
endif()"""

_METIS_FIND = """\
find_path(METIS_INCLUDE_DIR metis.h)
find_library(METIS_LIBRARY NAMES metis)
if(NOT METIS_INCLUDE_DIR OR NOT METIS_LIBRARY)
    message(FATAL_ERROR "METIS not found: install it (MSYS2: mingw-w64-ucrt-x86_64-metis, "
                        "apt: libmetis-dev, brew: metis)")
endif()"""

BIBLIOTECAS = (
    BibliotecaParceira(
        nome="gmsh", rotulo="Gmsh API",
        includes=(re.compile(r"^gmsh\.h(?:_cwrap)?$"),),
        header_teste="gmsh.h", libs=("gmsh",),
        cmake_find=_GMSH_FIND,
        cmake_link=("${GMSH_LIBRARY}",), cmake_include=("${GMSH_INCLUDE_DIR}",),
        pacotes={"msys2": "mingw-w64-ucrt-x86_64-gmsh", "apt": "libgmsh-dev",
                 "brew": "gmsh"},
    ),
    BibliotecaParceira(
        nome="nlohmann_json", rotulo="nlohmann::json",
        includes=(re.compile(r"^nlohmann/json(?:_fwd)?\.hpp$"), re.compile(r"^json\.hpp$")),
        header_teste="nlohmann/json.hpp",
        cmake_find="find_package(nlohmann_json 3 REQUIRED)",
        cmake_link=("nlohmann_json::nlohmann_json",),
        pacotes={"msys2": "mingw-w64-ucrt-x86_64-nlohmann-json",
                 "apt": "nlohmann-json3-dev", "brew": "nlohmann-json"},
    ),
    BibliotecaParceira(
        nome="eigen3", rotulo="Eigen3",
        includes=(re.compile(r"^(?:unsupported/)?Eigen/\w+$"),),
        header_teste="Eigen/Dense", subdirs=("eigen3",),
        # sem versão mínima: o Eigen 5 (MSYS2) rejeita "3.3" no ConfigVersion
        cmake_find="find_package(Eigen3 REQUIRED NO_MODULE)",
        cmake_link=("Eigen3::Eigen",),
        pacotes={"msys2": "mingw-w64-ucrt-x86_64-eigen3", "apt": "libeigen3-dev",
                 "brew": "eigen"},
    ),
    BibliotecaParceira(
        # Catch2 v2: single header, sem biblioteca; o main vem de
        # #define CATCH_CONFIG_MAIN (iMRS, divfreebubbles). Antes do v3 no
        # registro porque o regex do v3 também casaria catch2/catch.hpp.
        nome="catch2_v2", rotulo="Catch2 v2",
        includes=(re.compile(r"^catch2/catch\.hpp$"), re.compile(r"^catch\.hpp$")),
        header_teste="catch2/catch.hpp",
        cmake_find="find_package(Catch2 2 REQUIRED)",
        cmake_link=("Catch2::Catch2",),
        pacotes={"msys2": "(v2 is not packaged: vendor catch.hpp)", "apt": "catch2 (Ubuntu <= 22.04)",
                 "brew": "catch2@2"},
        sem_main=True,
    ),
    BibliotecaParceira(
        nome="catch2", rotulo="Catch2 v3",
        includes=(re.compile(r"^catch2/[\w/]+\.hpp$"),),
        header_teste="catch2/catch_test_macros.hpp", libs=("Catch2Main", "Catch2"),
        cmake_find="find_package(Catch2 3 REQUIRED)",
        cmake_link=("Catch2::Catch2WithMain",),
        pacotes={"msys2": "mingw-w64-ucrt-x86_64-catch", "apt": "catch2",
                 "brew": "catch2"},
        sem_main=True,
    ),
    BibliotecaParceira(
        nome="metis", rotulo="METIS",
        includes=(re.compile(r"^metis\.h$"),),
        header_teste="metis.h", libs=("metis",),
        cmake_find=_METIS_FIND,
        cmake_link=("${METIS_LIBRARY}",), cmake_include=("${METIS_INCLUDE_DIR}",),
        pacotes={"msys2": "mingw-w64-ucrt-x86_64-metis", "apt": "libmetis-dev",
                 "brew": "metis"},
    ),
)
_POR_NOME = {b.nome: b for b in BIBLIOTECAS}

_INCLUDE_ANY_RE = re.compile(r'^\s*#\s*include\s*[<"]([^>"]+)[>"]', re.MULTILINE)


def biblioteca_do_header(caminho: str):
    """A BibliotecaParceira dona do header (caminho como escrito no #include)."""
    caminho = caminho.strip()
    for bib in BIBLIOTECAS:
        if any(p.match(caminho) for p in bib.includes):
            return bib
    return None


def header_parceiro(caminho: str) -> bool:
    return biblioteca_do_header(caminho) is not None


def detectar_bibliotecas(codigo: str) -> list:
    """Bibliotecas parceiras incluídas pelo código, na ordem do registro."""
    usados = {getattr(biblioteca_do_header(inc), "nome", None)
              for inc in _INCLUDE_ANY_RE.findall(codigo or "")}
    return [b for b in BIBLIOTECAS if b.nome in usados]


def usa_json_hpp_avulso(codigo: str) -> bool:
    """`#include "json.hpp"` (cópia avulsa do single-header) em vez de
    `<nlohmann/json.hpp>`: precisa de -I<include>/nlohmann."""
    return any(inc.strip() == "json.hpp" for inc in _INCLUDE_ANY_RE.findall(codigo or ""))


# ── Onde os headers estão instalados ──────────────────────────────────────────
_DIRS_SISTEMA_CACHE = {}


def _dirs_do_compilador(compilador: str) -> list:
    """Pastas de include que o próprio compilador procura (g++ -v -E)."""
    if compilador in _DIRS_SISTEMA_CACHE:
        return _DIRS_SISTEMA_CACHE[compilador]
    dirs = []
    try:
        proc = subprocess.run([compilador, "-x", "c++", "-E", "-v", os.devnull],
                              capture_output=True, text=True, timeout=20)
        dentro = False
        for linha in proc.stderr.splitlines():
            if linha.startswith("#include <...> search starts here"):
                dentro = True
                continue
            if linha.startswith("End of search list"):
                break
            if dentro:
                d = linha.strip().replace(" (framework directory)", "")
                if d:
                    dirs.append(Path(d))
    except (OSError, subprocess.SubprocessError):
        pass
    _DIRS_SISTEMA_CACHE[compilador] = dirs
    return dirs


def _prefixos_extras(compilador: str = None) -> list:
    """Prefixos onde gerenciadores instalam SDKs (MSYS2, Homebrew, MacPorts,
    CMAKE_PREFIX_PATH) — o compilador nem sempre procura neles."""
    cands = []
    for var in ("CMAKE_PREFIX_PATH", "NEOPZ_PARCEIROS_PREFIX"):
        cands += [Path(p) for p in os.environ.get(var, "").split(os.pathsep) if p]
    for var in ("MSYSTEM_PREFIX", "MINGW_PREFIX"):
        if os.environ.get(var):
            cands.append(Path(os.environ[var]))
    if compilador:
        # <prefixo>/bin/g++  →  <prefixo>  (ex.: C:/msys64/ucrt64, /opt/local)
        cands.append(Path(compilador).resolve().parent.parent)
    cands += [Path("/usr/local"), Path("/opt/homebrew"), Path("/opt/local"), Path("/usr")]
    vistos, saida = set(), []
    for c in cands:
        if str(c) not in vistos:
            vistos.add(str(c))
            saida.append(c)
    return saida


def dirs_de_include(compilador: str = None) -> list:
    dirs = list(_dirs_do_compilador(compilador)) if compilador else []
    dirs += [p / "include" for p in _prefixos_extras(compilador)]
    vistos, saida = set(), []
    for d in dirs:
        if str(d) not in vistos and d.is_dir():
            vistos.add(str(d))
            saida.append(d)
    return saida


def localizar(bib: BibliotecaParceira, compilador: str = None):
    """Pasta de include onde `bib.header_teste` existe (já com a subpasta,
    ex.: /usr/include/eigen3), ou None se a biblioteca não está instalada."""
    for d in dirs_de_include(compilador):
        for sub in ("", *bib.subdirs):
            base = d / sub if sub else d
            if (base / bib.header_teste).is_file():
                return base
    return None


def flags_parceiras(codigo: str, compilador: str = None, linkar: bool = False) -> dict:
    """Flags de compilação (e de link, com `linkar`) para as bibliotecas
    parceiras usadas pelo código. Devolve
    {"cflags": [...], "ldflags": [...], "faltando": [BibliotecaParceira...],
     "usadas": [BibliotecaParceira...]}."""
    usadas = detectar_bibliotecas(codigo)
    cflags, ldflags, faltando = [], [], []
    sistema = {str(d) for d in (_dirs_do_compilador(compilador) if compilador else [])}
    for bib in usadas:
        base = localizar(bib, compilador)
        if base is None:
            faltando.append(bib)
            continue
        if str(base) not in sistema:
            cflags.append(f"-I{base}")
        if bib.nome == "nlohmann_json" and usa_json_hpp_avulso(codigo):
            cflags.append(f"-I{base / 'nlohmann'}")
        if linkar and bib.libs:
            raiz = base.parent if not bib.subdirs or base.name not in bib.subdirs else base.parent.parent
            for libdir in (raiz / "lib", raiz / "lib64"):
                if libdir.is_dir() and str(libdir.parent / "include") not in sistema:
                    ldflags += [f"-L{libdir}", f"-Wl,-rpath,{libdir}"]
                    break
            ldflags += [f"-l{lib}" for lib in bib.libs]
    return {"cflags": cflags, "ldflags": ldflags, "faltando": faltando, "usadas": usadas}


def descrever_faltando(faltando: list) -> str:
    partes = []
    for bib in faltando:
        pac = bib.pacotes
        partes.append(f"{bib.rotulo} (MSYS2: pacman -S {pac.get('msys2')}; "
                      f"apt: {pac.get('apt')}; brew: {pac.get('brew')})")
    return "partner library not installed: " + "; ".join(partes)


# ── Dependências transitivas e recursos do NeoPZ instalado ────────────────────
_LINK_LIBS_RE = re.compile(
    r'add_library\(NeoPZ::pz\b.*?INTERFACE_LINK_LIBRARIES\s+"([^"]*)"', re.DOTALL)
_LINK_LIBS_SOLTO_RE = re.compile(r'INTERFACE_LINK_LIBRARIES\s+"([^"]*)"')
_DEFINICOES_RE = re.compile(r'INTERFACE_COMPILE_DEFINITIONS\s+"([^"]*)"')
_LINK_ONLY_RE = re.compile(r'^\\?\$<LINK_ONLY:(.+)>$')
_ALVOS_CONHECIDOS = {
    "OpenMP::OpenMP_CXX": ["-fopenmp"],
    "OpenMP::OpenMP_C":   ["-fopenmp"],
    "Threads::Threads":   ["-pthread"],
}


def _ler_alvos(prefix: Path) -> str:
    alvos = Path(prefix) / "lib" / "cmake" / "neopz" / "NeoPZTargets.cmake"
    return alvos.read_text(encoding="utf-8") if alvos.is_file() else ""


def itens_link_neopz(prefix: Path) -> list:
    """Entradas brutas de INTERFACE_LINK_LIBRARIES do alvo NeoPZ::pz."""
    texto = _ler_alvos(prefix)
    casado = _LINK_LIBS_RE.search(texto) or _LINK_LIBS_SOLTO_RE.search(texto)
    if not casado:
        return []
    return [i for i in casado.group(1).split(";") if i.strip()]


def flags_link_transitivas(prefix: Path) -> list:
    """Converte INTERFACE_LINK_LIBRARIES em flags do g++: caminhos absolutos
    passam direto, nomes viram -l, `$<LINK_ONLY:...>` é desembrulhado e
    alvos importados conhecidos (OpenMP, Threads) viram as flags equivalentes.
    Alvos desconhecidos (ex.: MUMPS::MUMPS) e outras expressões geradoras
    são ignorados — o CMakeLists resolve esses pelo find_dependency."""
    flags = []
    for item in itens_link_neopz(prefix):
        item = item.strip()
        casado = _LINK_ONLY_RE.match(item)
        if casado:
            item = casado.group(1)
        if item in _ALVOS_CONHECIDOS:
            novos = _ALVOS_CONHECIDOS[item]
        elif "$<" in item or "::" in item:
            continue
        elif item.startswith("-"):
            novos = [item]
        elif os.path.isabs(item) or re.match(r"^[A-Za-z]:[/\\]", item):
            novos = [item] if Path(item).exists() else []
        elif re.match(r"^[\w.+-]+$", item):
            novos = [f"-l{item}"]
        else:
            continue
        for f in novos:
            if f not in flags:
                flags.append(f)
    return flags


RECURSOS = {
    "lapack": "PZ_USING_LAPACK",
    "metis":  "PZ_USING_METIS",
    "mkl":    "PZ_USING_MKL",
    "mumps":  "PZ_USING_MUMPS",
    "eigen":  "PZ_USING_EIGEN",   # USING_EIGEN: TPZEigenSparseMatrix por trás do TPZSSpStructMatrix
}


def definicoes_neopz(prefix: Path) -> list:
    """-D das INTERFACE_COMPILE_DEFINITIONS do NeoPZ::pz (sem as expressões
    geradoras): PZ_USING_LAPACK etc. precisam valer também na checagem de
    sintaxe, senão os blocos `#ifdef PZ_USING_*` do código não são vistos."""
    casado = _DEFINICOES_RE.search(_ler_alvos(prefix)) if prefix else None
    if not casado:
        return []
    return [f"-D{d}" for d in casado.group(1).split(";")
            if d and "$<" not in d and "\\$" not in d]


def recursos_neopz(prefix: Path) -> set:
    """Recursos opcionais com que o NeoPZ instalado foi compilado
    (PZ_USING_LAPACK, PZ_USING_METIS, ...), lidos do NeoPZTargets.cmake.
    OpenMP aparece como 'omp' quando o libpz linka OpenMP::OpenMP_CXX."""
    texto = _ler_alvos(prefix)
    defs = set()
    for casado in _DEFINICOES_RE.finditer(texto):
        defs.update(d.strip() for d in casado.group(1).split(";"))
    recursos = {nome for nome, macro in RECURSOS.items() if macro in defs}
    if any("OpenMP" in i for i in itens_link_neopz(prefix)):
        recursos.add("omp")
    return recursos


# Uso de API que só funciona se o NeoPZ foi compilado com o recurso. O
# segundo campo lista as alternativas: TPZSSpStructMatrix (simetrica) funciona
# com MKL (Pardiso) OU com Eigen (TPZEigenSparseMatrix, que deriva de
# TPZSYsmpMatrix). TPZSpStructMatrix (nao simetrica) so funciona com MKL.
_REQUER = (
    ("lapack", ("lapack",), re.compile(r"\bTPZLapackEigenSolver\b|\bTPZKrylovEigenSolver\b|\bTPZQuadEigenSolver\b")),
    ("metis",  ("metis",), re.compile(r"\bRenumType::EMetis\b|\bTPZMetis\b")),
    ("mkl",    ("mkl",), re.compile(r"\bPardiso\w*\b|\bTPZPardisoSolver\b|\bTPZSpStructMatrix\b")),
    ("mkl|eigen", ("mkl", "eigen"), re.compile(r"\bTPZSSpStructMatrix\b")),
    ("eigen",  ("eigen",), re.compile(r"\bTPZEigenSparseMatrix\b")),
    ("mumps",  ("mumps",), re.compile(r"\bTPZ\w*Mumps\w*\b|\bMumps\w*Solver\b")),
)
_GUARDA_RE = {nome: re.compile(r"#\s*(?:el)?if(?:def)?\b[^\n]*\b" + macro + r"\b")
              for nome, macro in RECURSOS.items()}


def recursos_requeridos(codigo: str) -> set:
    """Recursos opcionais do NeoPZ que o código usa SEM guarda de
    pré-processador (`#ifdef PZ_USING_LAPACK` ...). Com guarda o código é
    portátil: compila e roda em instalações sem o recurso. Um requisito com
    alternativas aparece como "mkl|eigen"."""
    requeridos = set()
    for nome, alternativas, padrao in _REQUER:
        if not padrao.search(codigo or ""):
            continue
        if any(_GUARDA_RE[a].search(codigo or "") for a in alternativas):
            continue
        requeridos.add(nome)
    return requeridos


def recursos_faltando(codigo: str, prefix: Path) -> list:
    if prefix is None:
        return []
    tem = recursos_neopz(prefix)
    return sorted(r for r in recursos_requeridos(codigo)
                  if not any(a in tem for a in r.split("|")))


# ── CMakeLists.txt ────────────────────────────────────────────────────────────
# libpz ESTÁTICO (padrão no MSYS2) exporta as dependências como alvos
# importados ($<LINK_ONLY:OpenMP::OpenMP_CXX>, MUMPS::MUMPS) que o
# NeoPZConfig.cmake não procura: sem isto o configure falha com
# "target OpenMP::OpenMP_CXX not found". Com libpz compartilhado é inócuo.
_CMAKE_DEPS_PZ = """
# a static libpz carries its dependencies as imported targets: find them
get_target_property(_pz_deps NeoPZ::pz INTERFACE_LINK_LIBRARIES)
if(_pz_deps MATCHES "OpenMP::")
    find_package(OpenMP REQUIRED)
endif()
if(_pz_deps MATCHES "Threads::")
    find_package(Threads REQUIRED)
endif()
if(_pz_deps MATCHES "MUMPS::")
    find_package(MUMPS CONFIG REQUIRED)
endif()
"""


def gerar_cmakelists(nome: str = "neopz_app", codigo: str = "") -> str:
    usadas = detectar_bibliotecas(codigo)
    finds = "".join(f"\n{b.cmake_find}\n" for b in usadas)
    links = ["NeoPZ::pz"] + [alvo for b in usadas for alvo in b.cmake_link]
    incs = ["${PZ_INCLUDE_DIRS}"] + [i for b in usadas for i in b.cmake_include]
    extra = ""
    if any(b.nome == "nlohmann_json" for b in usadas) and usa_json_hpp_avulso(codigo):
        extra += ("\n# the code uses #include \"json.hpp\" (single header): expose the nlohmann/ folder\n"
                  "get_target_property(_json_inc nlohmann_json::nlohmann_json INTERFACE_INCLUDE_DIRECTORIES)\n"
                  f"foreach(_d ${{_json_inc}})\n    target_include_directories({nome} PRIVATE ${{_d}}/nlohmann)\nendforeach()\n")
    if any(b.nome == "gmsh" for b in usadas):
        extra += ("\n# Windows: the program needs gmsh.dll next to it (or on PATH) to start\n"
                  "if(WIN32)\n"
                  f"    add_custom_command(TARGET {nome} POST_BUILD COMMAND ${{CMAKE_COMMAND}} -E echo\n"
                  "        \"If the program does not start, add the folder of gmsh.dll (e.g. C:/msys64/ucrt64/bin) to PATH\")\n"
                  "endif()\n")
    return (
        "cmake_minimum_required(VERSION 3.14)\n"
        f"project({nome} CXX)\n\n"
        "set(CMAKE_CXX_STANDARD 17)\n"
        "set(CMAKE_CXX_STANDARD_REQUIRED ON)\n\n"
        "find_package(NeoPZ REQUIRED)\n"
        f"{_CMAKE_DEPS_PZ}"
        f"{finds}\n"
        f"add_executable({nome} main.cpp)\n"
        f"target_link_libraries({nome} PRIVATE {' '.join(links)})\n"
        f"target_include_directories({nome} PRIVATE {' '.join(incs)})\n"
        f"{extra}"
    )


def dica_prefix_path() -> str:
    """-DCMAKE_PREFIX_PATH sugerido para achar os SDKs parceiros por plataforma."""
    if os.environ.get("MSYSTEM_PREFIX"):
        return os.environ["MSYSTEM_PREFIX"]
    if Path("/opt/homebrew").is_dir():
        return "/opt/homebrew"
    if Path("/opt/local/include").is_dir():
        return "/opt/local"
    return ""


def compilador_padrao() -> str:
    return shutil.which("g++") or shutil.which("c++") or ""
