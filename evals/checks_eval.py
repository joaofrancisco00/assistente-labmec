"""
Verificações reutilizáveis dos evals (eval_integracoes.py e casos_validacao.py).
Cada função devolve um check: recebe o resultado do pipeline e diz se passou.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.compilation import _extrair_blocos_codigo  # noqa: E402
from pipeline.cpp_parser import remover_comentarios  # noqa: E402
from pipeline.semantic_check import validar_semantica  # noqa: E402


def _codigo(r: dict) -> str:
    return remover_comentarios(_extrair_blocos_codigo(r["resposta"]) or r["resposta"])


def _tem(padrao: str):
    """Check: o CÓDIGO (sem comentários) casa o regex."""
    return lambda r: re.search(padrao, _codigo(r)) is not None


def _nao_tem(padrao: str):
    return lambda r: re.search(padrao, _codigo(r)) is None


def _codigo_nao_tem(padrao: str):
    """Como _nao_tem, mas só olha blocos de código: citar o nome na prosa
    para dizer que ele NÃO existe é a resposta certa."""
    return lambda r: re.search(padrao, remover_comentarios(
        _extrair_blocos_codigo(r["resposta"]) or "")) is None


def _prosa_tem(padrao: str):
    return lambda r: re.search(padrao, r["resposta"], re.IGNORECASE) is not None


def _compilou(r: dict) -> bool:
    return r["compilacao"]["status"] == "ok"


def _executou(r: dict) -> bool:
    return r.get("execucao", {}).get("status") == "ok"


def _sem_avisos_semanticos(r: dict) -> bool:
    return not validar_semantica(r["resposta"], r.get("pergunta"))


def _suposicoes_explicitas(r: dict) -> bool:
    """Programa de simulacao pedido sem os dados fisicos abre com "Assumptions".

    Passa quando nao se aplica (nao e programa de simulacao, ou a pergunta
    trouxe os valores): so reprova a resposta que inventou dados em silencio.
    """
    from pipeline.suposicoes import faltam_suposicoes
    return not faltam_suposicoes(r.get("pergunta") or "", r.get("resposta") or "")


def _sem_suposicoes_desnecessarias(r: dict) -> bool:
    """A pergunta ja trazia os valores: a resposta nao lista suposicoes."""
    from pipeline.suposicoes import perguntou_demais
    return not perguntou_demais(r.get("pergunta") or "", r.get("resposta") or "")
