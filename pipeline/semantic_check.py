import re
import yaml
from pathlib import Path

from .compilation import _extrair_blocos_codigo
from .cpp_parser import remover_comentarios
from .retrieval import _pergunta_e_explicativa

_PERGUNTA_COMPARATIVA_RE = re.compile(
    r'(?i)diferen[çc]a|difference|\bcompar|\bvs\.?\b|versus')
_PERGUNTA_DEBUG_RE = re.compile(
    r'(?i)\b(?:why\s+(?:does|do|is|did|am\s+i|are\s+my)|what\s+is\s+the\s+bug|'
    r'what\s+(?:step\s+)?did\s+i\s+(?:miss|forget)|'
    r'aborts?\s+with\s+debugstop|crashes?\s+at\s+runtime|'
    r'fails?\s+to\s+compile|is\s+it\s+safe\s+to|'
    r'por\s+que\s+.*(?:falha|aborta|erro|quebra)|qual\s+(?:é\s+|e\s+)?o\s+(?:bug|erro))\b')

_RULES_FILE = Path(__file__).parent / "rules" / "semantic.yaml"
_regras_cache = None

def _carregar_regras() -> list[dict]:
    global _regras_cache
    if _regras_cache is not None:
        return _regras_cache
    
    if not _RULES_FILE.exists():
        _regras_cache = []
        return _regras_cache

    with open(_RULES_FILE, "r", encoding="utf-8") as f:
        doc = yaml.safe_load(f) or {}
        _regras_cache = doc.get("rules", [])
        
    return _regras_cache

def validar_semantica(codigo: str, pergunta: str = None) -> list[str]:
    """
    Verifica se o código gerado pelo modelo fere regras semânticas
    de domínio do NeoPZ.
    Retorna uma lista de mensagens de aviso (strings) para as regras violadas.
    """
    erros = []
    if not codigo:
        return erros
    codigo = remover_comentarios(_extrair_blocos_codigo(codigo) or codigo)
    eh_nao_codigo = bool(pergunta) and (
        _pergunta_e_explicativa(pergunta)
        or bool(_PERGUNTA_COMPARATIVA_RE.search(pergunta))
        or bool(_PERGUNTA_DEBUG_RE.search(pergunta))
    )
    if eh_nao_codigo:
        return erros
    pedido_de_codigo = bool(pergunta)

    for regra in _carregar_regras():
        if regra.get("pergunta"):
            # pergunta_ignorar remove menções que a regra não deve ler
            # (ex: "Poisson's ratio" não é pedido de problema de Poisson)
            texto = (re.sub(regra["pergunta_ignorar"], " ", pergunta)
                     if regra.get("pergunta_ignorar") and pergunta else pergunta)
            if not pedido_de_codigo or not re.search(regra["pergunta"], texto):
                continue
        if regra.get("padrao") and not re.search(regra["padrao"], codigo):
            continue
        # Check requer:
        violado = bool(regra.get("requer")) and not re.search(regra["requer"], codigo)
        # Check incompativel_com:
        if not violado and regra.get("incompativel_com"):
            violado = bool(re.search(regra["incompativel_com"], codigo))
        if violado:
            erros.append(regra["aviso"])

    return erros
