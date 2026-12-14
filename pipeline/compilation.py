import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from .config import (
    NEOPZ_PREFIXES,
    NEOPZ_CXX,
    TIMEOUT_COMPILACAO,
    MAX_ERROS_RELATADOS,
)

# Casa QUALQUER bloco cercado, mas só captura (grupo 1) os de C++ ou sem
# linguagem; ```cmake/```bash/```python/```json são consumidos inteiros com
# grupo 1 = None — senão a cerca de FECHAMENTO deles abria um falso bloco C++.
_BLOCO_CODIGO_RE = re.compile(r"```(?:(?:cpp|c\+\+|cxx|cc|c)?[ \t]*\n(.*?)|[^\n`]+\n.*?)```",
                              re.DOTALL | re.IGNORECASE)
_INCLUDE_LINHA_RE = re.compile(r'^\s*#\s*include\s*[<"]')
_MAIN_RE          = re.compile(r'\bint\s+main\s*\(')
_DEF_TOPO_RE = re.compile(
    r'^(?:template\s*<|class\s+\w|struct\s+\w|namespace\s+\w'
    r'|[A-Za-z_][\w:<>,\s\*&]*[\s\*&][A-Za-z_]\w*\s*\([^;{}]*\)\s*(?:const\s*)?\{)',
    re.MULTILINE)

def _extrair_blocos_codigo(resposta: str) -> str:
    return "\n".join(b.strip() for b in _BLOCO_CODIGO_RE.findall(resposta) if b and b.strip())

_FECHA_TOPO_RE = re.compile(r'^\};?\s*$')


def cercar_codigo_solto(resposta: str) -> str:
    """Poe cercas ```cpp em volta de um programa escrito sem elas.

    O Fast as vezes devolve o programa cru (comeca em #include, sem ```), e a
    resposta fica sem codigo para compilar, executar e mostrar formatado
    (ineditas2: 3 de 30 respostas). O trecho vai da 1a linha #include ate a
    ultima chave de fechamento na coluna 0 (precisa ter main ou uma funcao);
    o texto antes e depois fica igual.
    """
    if not resposta or "```" in resposta:
        return resposta
    linhas = resposta.split("\n")
    inicio = next((i for i, linha in enumerate(linhas) if _INCLUDE_LINHA_RE.match(linha)), None)
    if inicio is None:
        return resposta
    fim = max((i for i in range(inicio, len(linhas)) if _FECHA_TOPO_RE.match(linhas[i])), default=None)
    trecho = "\n".join(linhas[inicio:fim + 1]) if fim is not None else ""
    if not (_MAIN_RE.search(trecho) or _DEF_TOPO_RE.search(trecho)):
        return resposta
    return "\n".join(linhas[:inicio] + ["```cpp"] + linhas[inicio:fim + 1] + ["```"] + linhas[fim + 1:])


def _programa_completo(resposta: str) -> bool:
    blocos = [b for b in _BLOCO_CODIGO_RE.findall(resposta) if b and b.strip()]
    return len(blocos) == 1 and len(_MAIN_RE.findall(blocos[0])) == 1

_ABRE_COND_RE  = re.compile(r'^\s*#\s*if(?:n?def)?\b')
_FECHA_COND_RE = re.compile(r'^\s*#\s*endif\b')


_SO_PREPROCESSADOR_RE = re.compile(r'^\s*(?:#|//|$)')


def _separar_includes(codigo: str) -> tuple[list, list]:
    """Separa as linhas de topo (#include e blocos #if...#endif feitos só de
    diretivas) do corpo do trecho. Um bloco condicional só de includes vai
    inteiro para o topo, com o #if junto: içar só o #include incluiria
    headers de recursos que não existem na instalação (ex.:
    TPZSSpStructMatrixMumps.h sem MUMPS), e deixá-lo no corpo o colocaria
    dentro de main(), onde um header não compila."""
    includes, corpo = [], []
    bloco, profundidade = [], 0
    for linha in codigo.splitlines():
        if profundidade:
            bloco.append(linha)
            if _ABRE_COND_RE.match(linha):
                profundidade += 1
            elif _FECHA_COND_RE.match(linha):
                profundidade -= 1
                if not profundidade:
                    so_diretivas = all(_SO_PREPROCESSADOR_RE.match(b) for b in bloco)
                    (includes if so_diretivas else corpo).extend(bloco)
                    bloco = []
            continue
        if _ABRE_COND_RE.match(linha):
            bloco, profundidade = [linha], 1
        elif _INCLUDE_LINHA_RE.match(linha):
            includes.append(linha)
        else:
            corpo.append(linha)
    corpo.extend(bloco)   # #if sem #endif: fica no corpo como veio
    return includes, corpo


def _montar_tu(codigo: str) -> str:
    includes, corpo = _separar_includes(codigo)

    vistos, incs = set(), []
    for inc in includes:
        chave = inc.strip()
        if not _INCLUDE_LINHA_RE.match(chave):   # diretiva de bloco condicional
            incs.append(chave)
        elif chave not in vistos:
            vistos.add(chave)
            incs.append(chave)

    corpo_txt = "\n".join(corpo).strip("\n")
    if _MAIN_RE.search(corpo_txt):
        return "\n".join(incs + ["", corpo_txt, ""])
    if _DEF_TOPO_RE.search(corpo_txt):
        return "\n".join(incs + ["", corpo_txt, "", "int main() { return 0; }", ""])
    return "\n".join(incs + ["", "int main() {", corpo_txt, "    return 0;", "}", ""])


_DIAG_ALUCINACAO = (
    re.compile(r"has no member named"),
    re.compile(r"no member named '[^']+' in"),
    re.compile(r"is not a member of"),
    re.compile(r"no matching function for call to '[^']*TPZ"),
    re.compile(r"no matching constructor for initialization of '[^']*TPZ"),
    re.compile(r"No such file or directory"),
    re.compile(r"file not found"),
    re.compile(r"'TPZ\w+' was not declared in this scope"),
    re.compile(r"'TPZ\w+' does not name a type"),
    re.compile(r"unknown type name 'TPZ\w+'"),
    re.compile(r"use of undeclared identifier 'TPZ\w+'"),
)

# Erros de símbolo não declarado citando nome NÃO-TPZ são artefato do recorte
# (a variável foi definida num trecho que o modelo não colou). Nome TPZ
# continua sendo alucinação (ver _DIAG_ALUCINACAO).
_ARTEFATO_RECORTE_RE = re.compile(
    r"^'(?!TPZ)[^']+' was not declared in this scope"
    r"|use of undeclared identifier '(?!TPZ)"
    r"|<expression error>"
    r"|declaration of '~\s*TPZ\w+' as non-member"
    r"|non-member function '[^']*' cannot have cv-qualifier"
    r"|redefinition of '(?:class|struct) TPZ\w+'")

_LINHA_ERRO_RE = re.compile(
    r'^[^\n]*?:\d+:(?:\d+:)?\s*(?:fatal\s+)?error:\s*(.+)$', re.MULTILINE)


def _erro_denuncia_alucinacao(mensagem: str) -> bool:
    return any(p.search(mensagem) for p in _DIAG_ALUCINACAO)


def _erro_relevante(mensagem: str, completo: bool) -> bool:
    """Erro que aponta problema real no código, não artefato do recorte.
    Além dos diagnósticos de API inexistente, qualquer erro que cite um
    tipo TPZ conta (ex: assinatura errada contra TPZMatrixSolver) — desde
    que não seja símbolo não-declarado de nome comum."""
    return (completo or _erro_denuncia_alucinacao(mensagem)
            or (re.search(r"\bTPZ\w+", mensagem)
                and not _ARTEFATO_RECORTE_RE.search(mensagem)))


# Variáveis convencionais dos exemplos/tutoriais NeoPZ que os snippets usam
# sem declarar ("assumindo cmesh = TPZCompMesh"). O stub `extern` deixa o
# g++ checar os métodos chamados nelas em vez de tudo virar artefato.
_STUBS_CONVENCIONAIS = {
    "cmesh":    ("TPZCompMesh *",     "pzcmesh.h"),
    "gmesh":    ("TPZGeoMesh *",      "pzgmesh.h"),
    "an":       ("TPZLinearAnalysis", "TPZLinearAnalysis.h"),
    "analysis": ("TPZLinearAnalysis", "TPZLinearAnalysis.h"),
    "gel":      ("TPZGeoEl *",        "pzgeoel.h"),
    "cel":      ("TPZCompEl *",       "pzcompel.h"),
}

_STUB_NDECL_RE = re.compile(
    r"'(\w+)' was not declared in this scope"
    r"|use of undeclared identifier '(\w+)'")


# g++ com locale UTF-8 (padrão no Linux) cita nomes com ‘…’ em vez de '…':
# os regexes de diagnóstico esperam aspas ASCII — força a mensagem em "C".
_ENV_COMPILADOR = {**os.environ, "LC_ALL": "C", "LANG": "C"}


def _neopz_prefix():
    env = os.environ.get("NEOPZ_PREFIX")
    candidatas = [Path(env)] if env else list(NEOPZ_PREFIXES)
    for c in candidatas:
        if (c / "lib" / "cmake" / "neopz" / "NeoPZTargets.cmake").is_file():
            return c
    return None


def _compilador_disponivel():
    for cand in (os.environ.get("NEOPZ_CXX"), NEOPZ_CXX, "g++", "c++"):
        if not cand:
            continue
        caminho = shutil.which(cand) if not os.path.isabs(cand) else (
            cand if os.path.exists(cand) else None)
        if caminho:
            return caminho
    return None


_INCLUDE_FLAGS_CACHE = {}
_INTERFACE_INCLUDES_RE = re.compile(
    r'INTERFACE_INCLUDE_DIRECTORIES\s+"([^"]+)"')


def _include_flags(prefix: Path) -> list:
    chave = str(prefix)
    if chave not in _INCLUDE_FLAGS_CACHE:
        alvos = prefix / "lib" / "cmake" / "neopz" / "NeoPZTargets.cmake"
        casado = _INTERFACE_INCLUDES_RE.search(alvos.read_text(encoding="utf-8"))
        if not casado:
            return []
        dirs = [d.replace("${_IMPORT_PREFIX}", str(prefix))
                for d in casado.group(1).split(";") if d.strip()]
        _INCLUDE_FLAGS_CACHE[chave] = [f"-I{d}" for d in dirs if Path(d).is_dir()]
    return _INCLUDE_FLAGS_CACHE[chave]


def _compilar_codigo(resposta: str, timeout: int = TIMEOUT_COMPILACAO) -> dict:
    codigo = _extrair_blocos_codigo(resposta)
    if not codigo.strip():
        return {"status": "sem_codigo", "erros": [], "ignorados": 0}

    prefix = _neopz_prefix()
    compilador = _compilador_disponivel()
    if prefix is None or compilador is None:
        motivo = ("NeoPZ installation not found" if prefix is None
                  else "C++ compiler not found")
        return {"status": "indisponivel", "erros": [], "ignorados": 0, "motivo": motivo}

    flags_include = _include_flags(prefix)
    if not flags_include:
        return {"status": "indisponivel", "erros": [], "ignorados": 0,
                "motivo": "the installation include path could not be read"}

    completo = _programa_completo(resposta)

    # Bibliotecas parceiras (Gmsh, nlohmann::json, Eigen3, ...): -I delas, e
    # se faltarem na máquina o "No such file" não pode virar "alucinação".
    from .integracoes import definicoes_neopz, descrever_faltando, flags_parceiras
    definicoes = definicoes_neopz(prefix)
    parceiras = flags_parceiras(codigo, compilador)
    if parceiras["faltando"]:
        return {"status": "indisponivel", "erros": [], "ignorados": 0,
                "motivo": descrever_faltando(parceiras["faltando"])}
    flags_include = [*flags_include, *parceiras["cflags"]]

    def _rodar(tu: str):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            fonte = Path(tmp) / "gerado.cpp"
            fonte.write_text(tu, encoding="utf-8")
            cmd = [compilador, "-fsyntax-only", "-std=gnu++17", "-w", *definicoes,
                   f"-fmax-errors={MAX_ERROS_RELATADOS * 2}",
                   *flags_include, str(fonte)]
            return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                                  env=_ENV_COMPILADOR)

    def _compilar_trecho(trecho: str):
        proc_local = _rodar(_montar_tu(trecho))
        if proc_local.returncode != 0 and not completo:
            # Fragmento com variável convencional não declarada: recompila
            # com stub `extern` para os erros seguintes (ex: método
            # inventado nela) deixarem de ser artefato do recorte.
            nomes = {n for par in _STUB_NDECL_RE.findall(proc_local.stderr)
                     for n in par if n in _STUBS_CONVENCIONAIS}
            if nomes:
                extras = sorted({_STUBS_CONVENCIONAIS[n][1] for n in nomes})
                externs = [f"extern {_STUBS_CONVENCIONAIS[n][0]} {n};"
                           for n in sorted(nomes)]
                tu_stub = ("\n".join(f'#include "{h}"' for h in extras)
                           + "\n" + "\n".join(externs)
                           + "\n" + _montar_tu(trecho))
                proc_local = _rodar(tu_stub)
        return proc_local

    try:
        proc = _compilar_trecho(codigo)
        blocos = [b.strip() for b in _BLOCO_CODIGO_RE.findall(resposta) if b and b.strip()]
        if (proc.returncode != 0 and not completo and len(blocos) > 1
                and "redeclaration of" in proc.stderr):
            # Múltiplos blocos ilustrativos independentes (ex.: 2 exemplos em
            # resposta explicativa que declaram `an`, `cmesh` ou `matids`):
            # recompila cada bloco no seu próprio escopo compartilhando os
            # #include presentes na resposta inteira.
            incs_comuns = "\n".join(
                l.strip() for l in codigo.splitlines() if _INCLUDE_LINHA_RE.match(l)
            )
            procs = [_compilar_trecho(f"{incs_comuns}\n{b}" if incs_comuns else b)
                     for b in blocos]
            if all(p.returncode == 0 for p in procs):
                return {"status": "ok", "erros": [], "ignorados": 0}
            stderr_combinado = "\n".join(p.stderr for p in procs if p.returncode != 0)
            proc = subprocess.CompletedProcess(proc.args, 1, "", stderr_combinado)
    except subprocess.TimeoutExpired:
        return {"status": "timeout", "erros": [], "ignorados": 0}

    if proc.returncode == 0:
        return {"status": "ok", "erros": [], "ignorados": 0}

    mensagens = _LINHA_ERRO_RE.findall(proc.stderr)
    relevantes, ignorados = [], 0
    for msg in mensagens:
        msg = msg.strip()
        if _erro_relevante(msg, completo):
            if msg not in relevantes:
                relevantes.append(msg)
        else:
            ignorados += 1

    if not relevantes:
        return {"status": "inconclusivo", "erros": [], "ignorados": ignorados}
    return {"status": "erros", "erros": relevantes[:MAX_ERROS_RELATADOS],
            "ignorados": ignorados}


_CLASSE_EM_DIAGNOSTICO_RE = re.compile(r"\bTPZ\w+")


def _classes_citadas_em_erros(erros: list, whitelist: set) -> set:
    citadas = set()
    for msg in erros:
        citadas.update(_CLASSE_EM_DIAGNOSTICO_RE.findall(msg))
    return {c for c in citadas if c in whitelist} if whitelist else citadas


_TRECHO_ENTRE_ASPAS_RE = re.compile(r"'([^']+)'")
_NOME_TIPO_RE = re.compile(r"\b[A-Z][A-Za-z0-9_]{2,}\b")


def _nomes_citados_em_erros(erros: list) -> set:
    nomes = set()
    for msg in erros:
        for trecho in _TRECHO_ENTRE_ASPAS_RE.findall(msg):
            nomes.update(n for n in _NOME_TIPO_RE.findall(trecho)
                         if not n.startswith("TPZ"))
    return nomes
