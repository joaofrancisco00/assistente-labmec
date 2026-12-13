import difflib
import re
from pathlib import Path

from .cpp_parser import (
    find_defined_tpz_classes,
    find_enum_value_uses,
    find_tpz_classes_in_code,
    find_suspicious_method_calls,
    remover_comentarios,
)
from .config import (
    HEADERS_SISTEMA,
)
from .compilation import _BLOCO_CODIGO_RE, _extrair_blocos_codigo, _neopz_prefix, _include_flags
from .integracoes import header_parceiro
from .retrieval import _pergunta_e_explicativa

_NEGACAO_CLASSE_RE = re.compile(
    r"(?i)\b(?:does\s+not\s+exist|doesn['’]t\s+exist|do\s+not\s+exist|no\s+longer\s+exist|"
    r"was\s+removed|been\s+removed|replaced\s+by|part\s+of\s+the\s+old|legacy\s+api|obsolete|deprecated|"
    r"not\s+(?:exist|a\s+real|a\s+valid|present|available|found|part\s+of|in\s+neopz)|"
    r"no\s+(?:such\s+)?(?:class|material|header)|there\s+is\s+no|does\s+not\s+have|doesn['’]t\s+have|"
    r"n[ãa]o\s+existe|inexistente)\b"
)


def _somente_codigo(texto: str) -> str:
    """Retorna os blocos de código fenced sem comentários; se não houver bloco
    fenced (ex.: testes passando C++ cru), cai para o texto inteiro sem comentários."""
    return remover_comentarios(_extrair_blocos_codigo(texto) or texto)


def _classe_negada_em_prosa(classe: str, resposta: str, pergunta: str = None) -> bool:
    """True quando uma classe inexistente não aparece em nenhum bloco de
    código da resposta e o texto em prosa explicitamente informa que ela não
    existe no NeoPZ, desde que a negação seja sobre a pergunta: a classe veio
    da PERGUNTA, ou o mesmo parágrafo nega também uma classe da pergunta
    ("there is no TPZGmshAPI, nor TPZGmshMesher"). Classe inventada pelo
    modelo fora desse contexto continua alucinação."""
    if not pergunta:
        return False
    da_pergunta = find_tpz_classes_in_code(pergunta)
    if not da_pergunta:
        return False
    codigo_blocos = remover_comentarios(_extrair_blocos_codigo(resposta))
    if classe in find_tpz_classes_in_code(codigo_blocos):
        return False
    prosa = _BLOCO_CODIGO_RE.sub(" ", resposta)
    for paragrafo in re.split(r"\n\s*\n", prosa):
        paragrafo = re.sub(r"[*_`]+", "", paragrafo)  # "does **not** have" → "does not have"
        if not (re.search(r"\b" + re.escape(classe) + r"\b", paragrafo)
                and _NEGACAO_CLASSE_RE.search(paragrafo)):
            continue
        if classe in da_pergunta or any(
                re.search(r"\b" + re.escape(c) + r"\b", paragrafo) for c in da_pergunta):
            return True
    return False

_INLINE_BACKTICK_RE = re.compile(r"`[^`\n]+`")


def _resposta_contem_codigo(resposta: str) -> bool:
    if "```" in resposta:
        # Só blocos C++ (ou sem linguagem) contam: uma resposta com apenas um
        # bloco ```bash caía no fallback de _somente_codigo, que valida a prosa
        # inteira — e a prosa cita classes sem #include (rodada 8: aviso falso
        # de "wrong headers" em r_erro_link, que só tinha o comando g++).
        return bool(_extrair_blocos_codigo(resposta))
    # Sem bloco fenced, citações em crase inline na prosa (ex.: `#include "..."`,
    # `TPZDarcyFlow(int id, int dim)`) são documentação em Markdown, não código.
    sem_inline = _INLINE_BACKTICK_RE.sub(" ", resposta)
    if re.search(r'#include\s*[<"]', sem_inline):
        return True
    if re.search(r'\bnew\s+TPZ\w+', sem_inline):
        return True
    return bool(re.search(r'\bTPZ\w+\s*[\*&]?\s*\w+\s*[=;(]', sem_inline))

def _validar_codigo(codigo: str, whitelist: set) -> list:
    if not whitelist:
        return []
    usadas = find_tpz_classes_in_code(codigo)
    return sorted(c for c in usadas if c not in whitelist)

_INCLUDE_RE       = re.compile(r'#include\s*[<"]([^>"]+\.h)[>"]')
_INCLUDE_ASPAS_RE = re.compile(r'#include\s*"([^"]+\.h)"')

def _extrair_includes(codigo: str, apenas_aspas: bool = False) -> list:
    regex = _INCLUDE_ASPAS_RE if apenas_aspas else _INCLUDE_RE
    return [Path(inc).name for inc in regex.findall(codigo)]

def _includes_com_caminho(codigo: str) -> dict:
    return {Path(inc).name: inc for inc in _INCLUDE_RE.findall(codigo)}

def _validar_includes(codigo: str, headers_whitelist: set) -> dict:
    if not headers_whitelist:
        return {}
    usados = _extrair_includes(codigo, apenas_aspas=True)
    caminhos = {Path(c).name: c for c in _INCLUDE_ASPAS_RE.findall(codigo)}
    problemas = {}
    for inc in usados:
        if inc in HEADERS_SISTEMA:
            continue
        if inc not in headers_whitelist:
            # Header de biblioteca parceira (#include "gmsh.h", "json.hpp"...)
            # é legítimo; header TPZ* inventado continua bloqueado.
            if header_parceiro(caminhos.get(inc, inc)) and not inc.startswith("TPZ"):
                continue
            problemas[inc] = difflib.get_close_matches(inc, headers_whitelist, n=3, cutoff=0.5)
    return problemas

def _include_para_header(caminho: str) -> str:
    partes = Path(caminho).parts
    if len(partes) >= 3 and partes[0] == "Material":
        return "/".join(partes[1:])
    return Path(caminho).name

_DIRS_NUNCA_INSTALADOS = ("needrefactor", "PerfTests", "UnitTest_PZ",
                          "Publications", "PerfUtil")

_INDISPONIVEL_CACHE = {}

def _motivo_indisponivel(caminho: str):
    if any(p in _DIRS_NUNCA_INSTALADOS for p in Path(caminho).parts[:-1]):
        return "not part of the NeoPZ build"

    prefix = _neopz_prefix()
    if prefix is None:
        return None

    chave = (str(prefix), caminho)
    if chave not in _INDISPONIVEL_CACHE:
        dirs = [Path(f[2:]) for f in _include_flags(prefix)]
        if not dirs:
            return None
        forma = _include_para_header(caminho)
        _INDISPONIVEL_CACHE[chave] = (None if any((d / forma).is_file() for d in dirs)
                                      else "não está nesta instalação do NeoPZ")
    return _INDISPONIVEL_CACHE[chave]

def _classes_indisponiveis(codigo: str, class_header_index: dict) -> dict:
    if not class_header_index:
        return {}
    indisponiveis = {}
    for classe in find_tpz_classes_in_code(_somente_codigo(codigo)):
        caminho = class_header_index.get(classe)
        if not caminho:
            continue
        motivo = _motivo_indisponivel(caminho)
        if motivo:
            indisponiveis[classe] = motivo
    return indisponiveis

def _validar_includes_por_classe(codigo: str, class_header_index: dict, collisions: dict) -> dict:
    if not class_header_index:
        return {}

    fonte = _somente_codigo(codigo)
    usadas = find_tpz_classes_in_code(fonte)
    includes_atuais = _includes_com_caminho(fonte)

    faltando = {}
    for classe in usadas:
        if classe in collisions:
            continue
        caminho = class_header_index.get(classe)
        if not caminho:
            continue
        if _motivo_indisponivel(caminho):
            continue
        forma_certa = _include_para_header(caminho)
        if includes_atuais.get(Path(caminho).name) != forma_certa:
            faltando[classe] = forma_certa
    return faltando

def _classificar_classes_definidas(codigo: str, whitelist: set, pergunta: str = None) -> tuple:
    """Separa as classes TPZ* definidas no corpo da resposta em 3 casos:
    (A) nome já existe no NeoPZ → redeclaradas (erro: não redeclarar);
    (B) derivada de base real e não citada na pergunta → "classe do usuário",
        não é alucinação;
    (C) fachada sem base real, ou citada na pergunta como se fosse NeoPZ →
        continua alucinação (fica de fora do retorno).
    Retorna (usuario: {nome: info}, redeclaradas: [nomes])."""
    fonte = _extrair_blocos_codigo(codigo) or codigo
    definidas = find_defined_tpz_classes(fonte)
    if not definidas:
        return {}, []
    citadas = find_tpz_classes_in_code(pergunta or "")
    whitelist = whitelist or set()
    usuario, redeclaradas = {}, []
    for nome, info in definidas.items():
        if nome in whitelist:
            # Só em pedido de código: pergunta explicativa pode colar um
            # trecho da declaração real da classe como ilustração
            if not pergunta or not _pergunta_e_explicativa(pergunta):
                redeclaradas.append(nome)
        elif any(b in whitelist for b in info["bases"]) and nome not in citadas:
            usuario[nome] = info
    return usuario, redeclaradas


def _validar_metodos(codigo: str, methods_whitelist: set, whitelist: set, class_methods_index: dict, inheritance_index: dict = None) -> tuple[list, list]:
    if not methods_whitelist:
        return [], []
    return find_suspicious_method_calls(_somente_codigo(codigo), methods_whitelist, whitelist, class_methods_index, inheritance_index)


_COMENTARIO_CPP_RE = re.compile(r'//[^\n]*|/\*.*?\*/', re.DOTALL)


def _validar_enums(codigo: str, enum_index: dict) -> dict:
    if not enum_index:
        return {}
    codigo = _COMENTARIO_CPP_RE.sub("", _extrair_blocos_codigo(codigo) or codigo)
    invalidos = {}
    for enum, valor in find_enum_value_uses(codigo, enum_index):
        if valor in {v for v, _ in enum_index[enum]}:
            continue
        onde_existe = sorted(k for k, vals in enum_index.items()
                             if k != enum and k.split("::")[-1] == enum
                             and valor in {v for v, _ in vals})
        invalidos[f"{enum}::{valor}"] = {"enum": enum, "validos": enum_index[enum],
                                         "existe_em": onde_existe}
    return invalidos


def _validar_namespaces(codigo: str, namespace_index: dict) -> dict:
    """{classe: namespace} das classes usadas SEM qualificação cujo índice
    diz que vivem num namespace (ex: TPZGeoQuad → pzgeom). Uso qualificado
    (`pzgeom::TPZGeoQuad`) ou `using namespace pzgeom;` já resolvem — a
    classe só vira problema se aparecer "pelada" em código (comentários não
    contam, como no resto da validação)."""
    if not namespace_index:
        return {}
    fonte = remover_comentarios(_extrair_blocos_codigo(codigo) or codigo)
    usadas = set(re.findall(r'\bTPZ[A-Z]\w+', fonte))
    faltando = {}
    for classe in usadas:
        ns = namespace_index.get(classe)
        if not ns:
            continue
        if re.search(r'\busing\s+namespace\s+' + re.escape(ns) + r'\s*;', fonte):
            continue
        if re.search(r'(?<![\w:])' + re.escape(classe) + r'\b', fonte):
            faltando[classe] = ns
    return faltando


_MAX_VALORES_ENUM = 20


def _descrever_enum_invalido(chave: str, info: dict) -> str:
    enum, valor = info["enum"], chave.split("::")[-1]
    validos = ", ".join(f"{v} ({c})" if c else v for v, c in info["validos"][:_MAX_VALORES_ENUM])
    if len(info["validos"]) > _MAX_VALORES_ENUM:
        validos += ", ..."
    texto = f"'{chave}' does not exist. Valid values of {enum}: {validos}"
    if info["existe_em"]:
        outros = ", ".join(f"{k}::{valor}" for k in info["existe_em"])
        texto += (f". Note: '{valor}' belongs to a DIFFERENT enum with the same name "
                  f"({outros}), which is only accepted by that class")
    return texto
