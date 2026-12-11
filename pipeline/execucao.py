import math
import os
import re
import shutil
import signal
import subprocess
import tempfile
import time
from pathlib import Path

from .compilation import (
    _ENV_COMPILADOR,
    _LINHA_ERRO_RE,
    _compilador_disponivel,
    _extrair_blocos_codigo,
    _include_flags,
    _montar_tu,
    _neopz_prefix,
    _programa_completo,
)
from .config import MAX_ERROS_RELATADOS, TIMEOUT_BUILD, TIMEOUT_EXECUCAO
from .cpp_parser import remover_comentarios
from .integracoes import (
    descrever_faltando,
    dica_prefix_path,
    flags_link_transitivas,
    flags_parceiras,
    gerar_cmakelists,
    recursos_faltando,
)

_MAX_LINHAS_SAIDA = 20
_MAX_CHARS_SAIDA = 2000
_IMPORTED_LOCATION_RE = re.compile(r'IMPORTED_LOCATION_\w+\s+"([^"]+)"')
_RAIZ_PROJETO = Path(__file__).resolve().parent.parent
_RAIZ_FONTE_NEOPZ = _RAIZ_PROJETO / "base_de_dados" / "neopz"
_RAIZ_RECEITAS = _RAIZ_PROJETO / "reference_solutions"
_DEBUGSTOP_RE = re.compile(r"breakpoint at (\S+?):(\d+)")
_FALHAS_EXECUCAO = {"crash", "erro_execucao", "timeout", "erro_build", "resultado_inconsistente"}
_MAX_VTKS, _MAX_BYTES_VTK = 5, 50_000_000
_PEDE_VTK_RE = re.compile(r'\bPostProcess\s*\(|\bTPZVTKGenerator\b')
_INCLUDE_LINHA_RE = re.compile(r'^\s*#\s*include\b[^\n]*', re.MULTILINE)
_ARQUIVO_MSH_RE = re.compile(r'"([^"\n]+\.msh)"')
_ARQUIVO_JSON_RE = re.compile(r'"([^"\n/\\]+\.json)"')
_FALHA_ARQUIVO_RE = re.compile(
    r"Couldn't open the file|Cannot open (?:the )?file|Failed to open file",
    re.IGNORECASE)
_LINHAS_ANTES, _LINHAS_DEPOIS = 8, 2
# Programa que lê o arquivo de entrada da linha de comando (argv[1]): sem o
# argumento ele imprime "Usage:" e sai com 1, o que não é erro do código
# (benchmark gmsh_leitura, dez/2026: 2 retries e um aviso falso).
_LE_ARGV_RE = re.compile(r"\bargv\s*\[\s*1\s*\]")
_USO_RE = re.compile(r"^\s*(?:Usage|Uso)\s*:", re.IGNORECASE | re.MULTILINE)
_DEFINICOES_RE = re.compile(r'INTERFACE_COMPILE_DEFINITIONS\s+"([^"]+)"')


def _execucao_ligada() -> bool:
    return os.environ.get("EXECUTAR_CODIGO") == "1"


def _dir_cmake(prefix: Path) -> Path:
    return prefix / "lib" / "cmake" / "neopz"


def _biblioteca_pz(prefix: Path):
    for alvo in sorted(_dir_cmake(prefix).glob("NeoPZTargets-*.cmake")):
        casado = _IMPORTED_LOCATION_RE.search(alvo.read_text(encoding="utf-8"))
        if casado:
            return Path(casado.group(1).replace("${_IMPORT_PREFIX}", str(prefix)))
    return None


def _definicoes(prefix: Path) -> list:
    alvos = _dir_cmake(prefix) / "NeoPZTargets.cmake"
    casado = _DEFINICOES_RE.search(alvos.read_text(encoding="utf-8")) if alvos.is_file() else None
    if not casado:
        return []
    return [f"-D{d}" for d in casado.group(1).split(";") if d and "$<" not in d and "\\$" not in d]


def _ultimas_linhas(texto: str) -> str:
    linhas = [l for l in texto.splitlines() if l.strip()]
    return "\n".join(linhas[-_MAX_LINHAS_SAIDA:])[-_MAX_CHARS_SAIDA:]


def _erros_de_build(stderr: str) -> list:
    erros = [m.strip() for m in _LINHA_ERRO_RE.findall(stderr)]
    if not erros:
        erros = [l.strip() for l in stderr.splitlines() if l.strip()][-MAX_ERROS_RELATADOS:]
    return erros[:MAX_ERROS_RELATADOS]


def _ler_vtk(caminho: Path) -> dict:
    linhas = caminho.read_text(encoding="utf-8", errors="replace").split("\n")
    pontos, campos, i = 0, {}, 0
    em_point_data = False
    tem_point_data = False
    while i < len(linhas):
        tokens = linhas[i].split()
        if tokens[:1] == ["POINT_DATA"] and len(tokens) >= 2:
            pontos = int(tokens[1])
            em_point_data = True
            tem_point_data = True
        elif tokens[:1] == ["CELL_DATA"]:
            em_point_data = False
        elif tokens[:1] == ["POINTS"] and pontos == 0 and len(tokens) >= 2:
            pontos = int(tokens[1])
        elif em_point_data and tokens[:1] in (["SCALARS"], ["VECTORS"]) and pontos:
            nome, n = tokens[1], pontos * (1 if tokens[0] == "SCALARS" else 3)
            i += 1
            if i < len(linhas) and linhas[i].startswith("LOOKUP_TABLE"):
                i += 1
            valores = []
            while len(valores) < n and i < len(linhas):
                valores += [float(x) for x in linhas[i].split()]
                i += 1
            finitos = [abs(v) for v in valores if math.isfinite(v)]
            campos[nome] = {"nao_finitos": len(valores) - len(finitos),
                            "max_abs": max(finitos, default=0.0)}
            continue
        i += 1
    return {"pontos": pontos, "campos": campos, "tem_point_data": tem_point_data}


def _analisar_vtks(pasta: Path) -> dict:
    resumo = {}
    candidatos = sorted(set(pasta.rglob("*.vtk")) | set(pasta.rglob("*.vtu")))
    for vtk in candidatos[:_MAX_VTKS]:
        if vtk.stat().st_size <= _MAX_BYTES_VTK:
            if vtk.suffix == ".vtu":
                resumo[vtk.name] = {"pontos": max(1, vtk.stat().st_size), "campos": {}}
                continue
            try:
                resumo[vtk.name] = _ler_vtk(vtk)
            except (ValueError, IndexError):
                continue
    return resumo


def _codigo_pede_vtk(codigo: str) -> bool:
    limpo = _INCLUDE_LINHA_RE.sub("", remover_comentarios(codigo))
    return bool(_PEDE_VTK_RE.search(limpo))


def _checar_resultado(codigo: str, vtks: dict) -> list:
    pede_solucao_vtk = _codigo_pede_vtk(codigo)
    if not vtks:
        return (["The code calls PostProcess/TPZVTKGenerator, but no .vtk file was written."]
                if pede_solucao_vtk else [])
    if pede_solucao_vtk and not any(v.get("tem_point_data", bool(v.get("campos"))) for v in vtks.values()):
        return ["The code calls PostProcess/TPZVTKGenerator, but no solution .vtk (POINT_DATA) was written "
                "(missing AutoBuild()?)."]
    problemas = []
    for arquivo, info in vtks.items():
        if info["pontos"] == 0:
            problemas.append(f"{arquivo} has 0 points: the computational mesh is empty "
                             "(missing AutoBuild()? material ids that do not match the geometric mesh?).")
            continue
        for nome, campo in info["campos"].items():
            if campo["nao_finitos"]:
                problemas.append(f"Field {nome} in {arquivo} has {campo['nao_finitos']} NaN/Inf values: "
                                 "the system is probably singular (missing boundary condition, "
                                 "wrong solver or material parameters).")
        zerados = [n for n, c in info["campos"].items() if c["max_abs"] == 0 and not c["nao_finitos"]]
        nao_zerados = [n for n, c in info["campos"].items() if c["max_abs"] > 0]
        if zerados and nao_zerados:
            problemas.append(f"Field(s) {', '.join(zerados)} in {arquivo} are zero at all "
                             f"{info['pontos']} points, while {', '.join(nao_zerados)} are not. "
                             "Check how the material is constructed (constitutive parameters, "
                             "constructor arguments).")
    return problemas


def _preparar_arquivos_entrada(codigo: str, pasta_tmp: Path) -> set:
    """Copia para a pasta de execução os arquivos de entrada que o programa
    lê: os .msh das receitas (o primeiro serve de padrão para qualquer nome
    de .msh citado no código) e os .json de parâmetros (idem para .json)."""
    copiados = _copiar_amostras(codigo, pasta_tmp, "*.msh", _ARQUIVO_MSH_RE)
    copiados |= _copiar_amostras(codigo, pasta_tmp, "*.json", _ARQUIVO_JSON_RE)
    return copiados


def _copiar_amostras(codigo: str, pasta_tmp: Path, padrao: str, regex) -> set:
    copiados = set()
    mshs = sorted(_RAIZ_RECEITAS.glob(f"task_*/{padrao}")) if _RAIZ_RECEITAS.is_dir() else []
    for msh in mshs:
        destino = pasta_tmp / msh.name
        if not destino.exists():
            shutil.copy(msh, destino)
            copiados.add(msh.name)
    if mshs:
        padrao_msh = mshs[0]
        for nome_rel in regex.findall(codigo):
            alvo = pasta_tmp / Path(nome_rel).name
            if not alvo.exists():
                shutil.copy(padrao_msh, alvo)
                copiados.add(alvo.name)
    return copiados


def _argumentos_programa(codigo: str, pasta_tmp: Path) -> list:
    """Se o programa lê argv[1], passa o arquivo de entrada de exemplo que
    combina com ele (.msh para quem usa o Gmsh, .json para quem lê JSON)."""
    if not _LE_ARGV_RE.search(codigo):
        return []
    preferidos = []
    if re.search(r"\.msh\b|Gmsh", codigo):
        preferidos.append("*.msh")
    if re.search(r"\.json\b|nlohmann", codigo):
        preferidos.append("*.json")
    for padrao in preferidos:
        candidatos = sorted(pasta_tmp.glob(padrao))
        if candidatos:
            return [candidatos[0].name]
    return []


def _env_execucao(compilador: str, biblioteca: Path) -> dict:
    """Ambiente para RODAR o programa compilado. No Windows as DLLs são
    procuradas no PATH: no Git Bash o libstdc++-6.dll do próprio Git
    (mingw64) vem antes do MSYS2 ucrt64 e o programa cai com 0xC0000139 /
    0xC0000005. Pôr a pasta do compilador (e a do libpz) na frente garante
    as DLLs do mesmo toolchain que compilou."""
    env = dict(os.environ)
    if os.name != "nt":
        return env
    pastas = []
    exe = shutil.which(compilador) or compilador
    for pasta in (os.path.dirname(os.path.realpath(exe)), os.path.dirname(str(biblioteca))):
        if os.path.isdir(pasta) and pasta not in pastas:
            pastas.append(pasta)
    env["PATH"] = os.pathsep.join(pastas + [env.get("PATH", "")])
    return env


def _executar_codigo(resposta: str, timeout: int = TIMEOUT_EXECUCAO) -> dict:
    if not _programa_completo(resposta):
        return {"status": "nao_aplicavel"}

    prefix = _neopz_prefix()
    compilador = _compilador_disponivel()
    biblioteca = _biblioteca_pz(prefix) if prefix else None
    includes = _include_flags(prefix) if prefix else []
    if not (prefix and compilador and biblioteca and biblioteca.is_file() and includes):
        return {"status": "indisponivel", "motivo": "NeoPZ library or compiler not found"}

    codigo_extraido = _extrair_blocos_codigo(resposta)
    parceiras = flags_parceiras(codigo_extraido, compilador, linkar=True)
    if parceiras["faltando"]:
        return {"status": "indisponivel", "motivo": descrever_faltando(parceiras["faltando"])}
    faltam = recursos_faltando(codigo_extraido, prefix)
    if faltam:
        nomes = [" or ".join(a.upper() for a in f.split("|")) for f in faltam]
        opcoes = [" / ".join(f"USING_{a.upper()}=ON" for a in f.split("|")) for f in faltam]
        guardas = [" || ".join(f"defined(PZ_USING_{a.upper()})" for a in f.split("|")) for f in faltam]
        return {"status": "indisponivel",
                "motivo": "this NeoPZ installation was built without " + ", ".join(nomes)
                          + " (rebuild with " + "; ".join(opcoes)
                          + ", or guard the code with #if " + " / ".join(guardas) + ")"}
    transitivas = flags_link_transitivas(prefix)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        pasta_tmp = Path(tmp)
        fonte = pasta_tmp / "main.cpp"
        programa = pasta_tmp / ("programa.exe" if os.name == "nt" else "programa")
        fonte.write_text(_montar_tu(codigo_extraido), encoding="utf-8")
        extra_libs = ["-latomic"] if os.name == "nt" and biblioteca.suffix == ".a" else []
        omp = ["-fopenmp"] if "-fopenmp" in transitivas else []
        cmd = [compilador, "-std=gnu++17", "-O0", "-w", *omp, *_definicoes(prefix), *includes,
               *parceiras["cflags"], str(fonte), "-o", str(programa),
               f"-Wl,-rpath,{biblioteca.parent}", str(biblioteca),
               *[f for f in transitivas if f != "-fopenmp"],
               *parceiras["ldflags"], *extra_libs]
        try:
            build = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT_BUILD,
                                   env=_ENV_COMPILADOR)
        except subprocess.TimeoutExpired:
            return {"status": "timeout_build"}
        if build.returncode != 0:
            return {"status": "erro_build", "erros": _erros_de_build(build.stderr)}

        entradas = _preparar_arquivos_entrada(codigo_extraido, pasta_tmp)
        inicio = time.monotonic()
        try:
            argumentos = _argumentos_programa(codigo_extraido, pasta_tmp)
            proc = subprocess.run([str(programa), *argumentos], cwd=tmp, capture_output=True, text=True,
                                  errors="replace", stdin=subprocess.DEVNULL, timeout=timeout,
                                  env=_env_execucao(compilador, biblioteca))
        except subprocess.TimeoutExpired as e:
            saida = (e.stdout or b"").decode(errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or "")
            return {"status": "timeout", "saida": _ultimas_linhas(saida), "timeout_s": timeout}

        vtks = _analisar_vtks(pasta_tmp) if proc.returncode == 0 else {}
        ignorar = {"main.cpp", programa.name} | entradas
        resultado = {
            "saida":        _ultimas_linhas(proc.stdout + "\n" + proc.stderr),
            "arquivos":     sorted(p.name for p in pasta_tmp.iterdir()
                                   if p.name not in ignorar),
            "tempo_s":      round(time.monotonic() - inicio, 2),
            "codigo_saida": proc.returncode,
        }
    problemas = _checar_resultado(codigo_extraido, vtks) if proc.returncode == 0 else []
    if problemas:
        resultado["status"] = "resultado_inconsistente"
        resultado["problemas_resultado"] = problemas
    elif proc.returncode == 0:
        resultado["status"] = "ok"
    elif _FALHA_ARQUIVO_RE.search(resultado["saida"]):
        resultado["status"] = "falha_ambiente"
    elif proc.returncode > 0 and _USO_RE.search(resultado["saida"]):
        resultado["status"] = "nao_aplicavel"
        resultado["motivo"] = "the program needs command-line arguments"
    elif proc.returncode < 0:
        resultado["status"] = "crash"
        resultado["sinal"] = signal.Signals(-proc.returncode).name
    elif os.name == "nt" and (proc.returncode >= 0x80000000 or proc.returncode == 0x40000015):
        resultado["status"] = "crash"
        resultado["sinal"] = f"0x{proc.returncode:08X}"
    else:
        resultado["status"] = "erro_execucao"
    return resultado


def _execucao_falhou(execucao: dict) -> bool:
    return execucao.get("status") in _FALHAS_EXECUCAO


def _trecho_fonte_neopz(caminho: str, linha: int):
    partes = Path(caminho).parts
    for i in range(len(partes)):
        if Path(partes[i]).anchor:
            continue
        candidato = _RAIZ_FONTE_NEOPZ.joinpath(*partes[i:])
        if candidato.is_file() and candidato.is_relative_to(_RAIZ_FONTE_NEOPZ):
            break
    else:
        return None, None
    linhas = candidato.read_text(encoding="utf-8", errors="replace").splitlines()
    inicio, fim = max(0, linha - 1 - _LINHAS_ANTES), min(len(linhas), linha + _LINHAS_DEPOIS)
    trecho = "\n".join(f"{n + 1:5d}  {linhas[n]}" for n in range(inicio, fim))
    return str(candidato.relative_to(_RAIZ_FONTE_NEOPZ)), trecho


def _descrever_falha_execucao(execucao: dict) -> str:
    status = execucao.get("status")
    if status not in _FALHAS_EXECUCAO:
        return ""
    partes = [{
        "crash":         f"The program crashed ({execucao.get('sinal', 'signal')}).",
        "erro_execucao": f"The program exited with exit code {execucao.get('codigo_saida')}.",
        "timeout":       (f"The program did not finish within {execucao.get('timeout_s')}s "
                          "(mesh too large, or a loop that never ends)."),
        "erro_build":    "The program compiled but failed to link against libpz.",
        "resultado_inconsistente": "The program ran and exited with code 0, but its result is "
                                   "inconsistent:",
    }[status]]
    partes.extend(f"  - {p}" for p in execucao.get("problemas_resultado", []))
    saida = execucao.get("saida") or "\n".join(execucao.get("erros", []))
    if saida:
        partes.append("Program output (last lines):\n" + saida)
    paradas = list(_DEBUGSTOP_RE.finditer(saida))
    if paradas:
        caminho, linha = paradas[-1].group(1), int(paradas[-1].group(2))
        relativo, trecho = _trecho_fonte_neopz(caminho, linha)
        if trecho:
            partes.append(f"NeoPZ stopped (DebugStop) at {relativo}:{linha}. The check that "
                          f"failed is in this NeoPZ source excerpt:\n{trecho}")
    return "\n".join(partes)


def _gerar_cmakelists(nome: str = "neopz_app", codigo: str = "") -> str:
    """CMakeLists.txt do programa; com `codigo`, inclui os find_package das
    bibliotecas parceiras que ele usa (Gmsh, nlohmann::json, Eigen3...)."""
    return gerar_cmakelists(nome, codigo)


def _instrucoes_cmake(resposta: str, nome: str = "neopz_app") -> str:
    if not _programa_completo(resposta):
        return ""
    prefix = _neopz_prefix()
    neopz_dir = _dir_cmake(prefix).as_posix() if prefix else "/path/to/neopz/lib/cmake/neopz"
    compilador = _compilador_disponivel()
    cxx = f" \\\n      -DCMAKE_CXX_COMPILER={compilador}" if compilador else ""
    codigo = _extrair_blocos_codigo(resposta)
    if flags_parceiras(codigo)["usadas"] and dica_prefix_path():
        cxx += f" \\\n      -DCMAKE_PREFIX_PATH={dica_prefix_path()}"
    return (
        "**How to build and run** — save the code as `main.cpp` and, next to it, this "
        "`CMakeLists.txt`:\n\n"
        f"```cmake\n{_gerar_cmakelists(nome, codigo)}```\n\n"
        "```bash\n"
        f"cmake -S . -B build -DNeoPZ_DIR={neopz_dir}{cxx}\n"
        "cmake --build build\n"
        f"./build/{nome}\n"
        "```\n\n"
        "Use the same compiler that built NeoPZ."
    )
