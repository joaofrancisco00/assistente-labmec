"""Memoria de respostas aprovadas.

Uma resposta do uso real que uma pessoa aprovou na fila de revisao
(evals/fila_revisao.py memorizar <id>) e que compilou e rodou de novo na
hora de memorizar vira um arquivo em MEMORIA_DIR. O indexer_wiki.py indexa
esses arquivos na colecao da wiki com tipo "doc_memoria"; na busca, a
resposta aprovada cuja PERGUNTA mais se parece com a nova entra no contexto
(no maximo uma, e so acima de MEMORIA_MIN_SCORE).

A pasta fica fora do git (.gitignore): sao dados do uso real da instalacao.
"""
import json
import os
import re
from pathlib import Path

from langchain_core.documents import Document

RAIZ = Path(__file__).resolve().parent.parent
TIPO_MEMORIA = "doc_memoria"
_CABECALHO_RE = re.compile(r"^<!--\s*memoria\s*(\{.*?\})\s*-->\s*\n", re.DOTALL)


def memoria_ativa() -> bool:
    return os.environ.get("MEMORIA_RESPOSTAS", "1").strip().lower() not in ("0", "false", "no", "nao")


def memoria_dir() -> Path:
    return Path(os.environ.get("MEMORIA_DIR") or RAIZ / "memoria_aprovada")


def memoria_min_score() -> float:
    return float(os.environ.get("MEMORIA_MIN_SCORE", "3.0"))


def salvar_memoria(rid: str, pergunta: str, resposta: str, consulta: str = None,
                   pasta: Path = None) -> Path:
    """Grava a resposta aprovada; o mesmo id sobrescreve (idempotente).

    `consulta` e a pergunta como a busca a viu (traduzida para ingles quando
    o usuario escreveu em portugues); e ela que se compara com a nova busca.
    """
    pasta = pasta or memoria_dir()
    pasta.mkdir(parents=True, exist_ok=True)
    meta = {"id": rid, "pergunta": pergunta.strip(), "consulta": (consulta or pergunta).strip()}
    texto = (f"<!-- memoria {json.dumps(meta, ensure_ascii=False)} -->\n"
             f"# Approved answer\n\nQuestion: {pergunta.strip()}\n\n{resposta.strip()}\n")
    arq = pasta / f"{rid}.md"
    arq.write_text(texto, encoding="utf-8")
    return arq


def carregar_documentos(pasta: Path = None) -> list:
    """Documentos para o indexer: metadados com a pergunta original."""
    pasta = pasta or memoria_dir()
    docs = []
    if not pasta.exists():
        return docs
    for arq in sorted(pasta.glob("*.md")):
        texto = arq.read_text(encoding="utf-8", errors="replace")
        m = _CABECALHO_RE.match(texto)
        if not m:
            continue
        meta = json.loads(m.group(1))
        docs.append(Document(
            page_content=texto[m.end():].strip(),
            metadata={"source": str(arq), "tipo": TIPO_MEMORIA, "prioridade": "alta",
                      "titulo": "approved answer " + meta["id"], "pergunta": meta.get("consulta") or meta["pergunta"],
                      "classes_usadas": ", ".join(sorted(set(re.findall(r"\bTPZ[A-Z]\w+", texto))))},
        ))
    return docs


def buscar_memoria(wiki_db, pergunta: str, reranker=None, min_score: float = None) -> list:
    """A resposta aprovada mais parecida, comparando PERGUNTA com pergunta.

    O reranker compara a pergunta nova com a pergunta memorizada (e nao com
    a resposta inteira, que e quase toda codigo). Devolve [] ou [doc].
    """
    if wiki_db is None:
        return []
    try:
        candidatos = wiki_db.similarity_search(pergunta, k=4, filter={"tipo": TIPO_MEMORIA})
    except Exception:
        return []
    candidatos = [d for d in candidatos if d.metadata.get("tipo") == TIPO_MEMORIA]
    if not candidatos:
        return []
    if reranker is None:
        from .retrieval import _get_reranker
        reranker = _get_reranker()
    scores = reranker.predict([[pergunta, d.metadata.get("pergunta", "")] for d in candidatos])
    score, melhor = max(zip([float(s) for s in scores], candidatos, strict=True), key=lambda x: x[0])
    limite = memoria_min_score() if min_score is None else min_score
    if score < limite:
        return []
    melhor.metadata["rerank_score"] = score
    print(f"  🧠 Resposta aprovada parecida entrou no contexto (score {score:.1f})")
    return [melhor]
