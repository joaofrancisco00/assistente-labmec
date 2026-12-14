"""Votos 👍/👎 e comentarios do app → logs/feedback.jsonl.

Cada voto leva o `id` da resposta (hash do texto mostrado), e o comentario
opcional de um 👎 entra como outra linha com o mesmo `id`. A fila de revisao
(evals/fila_revisao.py) junta as duas coisas com logs/interacoes.jsonl.
"""
import datetime
import hashlib
import json
from pathlib import Path

FEEDBACK_FILE = Path("./logs/feedback.jsonl")
MAX_COMENTARIO = 500
MAX_RESPOSTA = 4000


def id_resposta(texto: str) -> str:
    return hashlib.sha1(str(texto).strip().encode("utf-8")).hexdigest()[:12]


def _agora() -> str:
    return datetime.datetime.now().isoformat(timespec="seconds")


def _gravar(registro: dict, arquivo: Path) -> None:
    arquivo = Path(arquivo)
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    with arquivo.open("a", encoding="utf-8") as f:
        f.write(json.dumps(registro, ensure_ascii=False) + "\n")


def registrar_voto(gostou: bool, resposta: str, arquivo: Path = FEEDBACK_FILE) -> str:
    """Grava o voto e devolve o id da resposta (para ligar o comentario)."""
    rid = id_resposta(resposta)
    _gravar({"tipo": "voto", "quando": _agora(), "id": rid, "gostou": bool(gostou),
             "resposta": str(resposta)[:MAX_RESPOSTA]}, arquivo)
    return rid


def registrar_comentario(rid: str, comentario: str, arquivo: Path = FEEDBACK_FILE) -> bool:
    """Comentario curto sobre um 👎. Vazio ou sem voto antes: nao grava."""
    comentario = " ".join(str(comentario or "").split())[:MAX_COMENTARIO]
    if not rid or not comentario:
        return False
    _gravar({"tipo": "comentario", "quando": _agora(), "id": rid,
             "comentario": comentario}, arquivo)
    return True


def texto_do_like(valor) -> str:
    """O Gradio entrega a resposta como str, dict ou lista de partes."""
    if isinstance(valor, dict):
        valor = valor.get("value", valor.get("text", str(valor)))
    if isinstance(valor, list):
        valor = "\n".join(texto_do_like(v) for v in valor)
    return str(valor)
