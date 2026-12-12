"""Consulta da busca em inglês para perguntas em português.

O embedding (bge-base-en) e o reranker (ms-marco-MiniLM) só entendem inglês.
Com a pergunta em português o reranker dá nota baixa a todos os documentos e
os cortes descartam tudo: na rodada 8, 7 perguntas chegaram ao modelo com o
contexto vazio. No teste da busca (evals/eval_busca.py, 60 perguntas), as
mesmas perguntas acharam 74/99 fatos em português e 98/99 em inglês.

Só a CONSULTA da busca é traduzida; o modelo continua recebendo a pergunta
original e responde na língua do usuário. A tradução é uma chamada curta ao
mesmo LLM (modo rápido). Se falhar, a busca segue com a pergunta original e
sem os cortes de score, que em português descartariam tudo (sem corte:
89/99 fatos, contra 74/99 com corte).
"""
import os
import re

from . import llm_cache

# Palavras que só aparecem em português (nada de "a", "do", "no", "as", que
# também são inglês). Duas ou mais na prosa → pergunta em português.
_PALAVRAS_PT_RE = re.compile(
    r"\b(como|qual|quais|que|uma|n[ãa]o|pra|para|ent[ãa]o|meu|minha|tenho|fa[çc]o|[ée]|t[áa]|"
    r"escreva|escreve|programa|malha|solu[çc][ãa]o|contorno|dom[íi]nio|erro|est[áa]|preciso|quero|"
    r"posso|porque|onde|quando|cada|com|sem|isso|esse|essa|resolver|usar|elementos?|matriz|"
    r"condi[çc][ãa]o|ponto|valor|depois|antes|tamb[ée]m|mas|ou|pelo|pela|num|numa|dos|das|aos)\b",
    re.IGNORECASE)
_BLOCO_RE = re.compile(r"```.*?```", re.DOTALL)
_INLINE_RE = re.compile(r"`[^`\n]+`")
_MARCA = "[[C{}]]"

_PROMPT = (
    "Translate the user's question below into English. It will be used only as a search query "
    "over the documentation of the NeoPZ C++ finite element library. Keep every class name, "
    "method name, identifier, number, formula and every [[C<n>]] marker exactly as written. "
    "Reply with the translated question only, without any comment.\n\nQuestion:\n"
)


def traducao_ativa() -> bool:
    return os.environ.get("TRADUZIR_BUSCA", "1").strip().lower() not in ("0", "false", "no", "nao")


def parece_portugues(texto: str) -> bool:
    prosa = _INLINE_RE.sub(" ", _BLOCO_RE.sub(" ", texto or ""))
    return len(_PALAVRAS_PT_RE.findall(prosa)) >= 2


def _proteger_codigo(texto: str) -> tuple:
    trechos = []

    def guardar(m):
        trechos.append(m.group(0))
        return _MARCA.format(len(trechos) - 1)
    return _INLINE_RE.sub(guardar, _BLOCO_RE.sub(guardar, texto)), trechos


def _restaurar_codigo(texto: str, trechos: list) -> str:
    for i, trecho in enumerate(trechos):
        texto = texto.replace(_MARCA.format(i), trecho)
    return texto


def _texto_da_resposta(ret) -> str:
    texto = getattr(ret, "content", ret)
    if isinstance(texto, list):
        texto = "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in texto)
    return texto if isinstance(texto, str) else ""


def consulta_para_busca(pergunta: str, llm) -> tuple:
    """Devolve (consulta, traduzida). Pergunta em inglês volta igual."""
    if not traducao_ativa() or llm is None or not parece_portugues(pergunta):
        return pergunta, False
    protegida, trechos = _proteger_codigo(pergunta)
    prompt = _PROMPT + protegida
    traducao = llm_cache.buscar(llm, prompt)
    if traducao is None:
        try:
            limite = {"timeout": 30} if type(llm).__name__ == "ChatOpenAI" else {}
            traducao = _texto_da_resposta(llm.invoke(prompt, **limite)).strip()
        except Exception as e:  # noqa: BLE001 — sem tradução, a busca segue com o original
            print(f"  ⚠️  Tradução da consulta falhou ({type(e).__name__}); busca com a pergunta original.")
            return pergunta, False
        # Saída que não parece tradução (vazia, enorme ou que perdeu o código)
        if (not traducao or len(traducao) > 3 * len(protegida) + 200
                or any(_MARCA.format(i) not in traducao for i in range(len(trechos)))):
            print("  ⚠️  Tradução da consulta descartada; busca com a pergunta original.")
            return pergunta, False
        llm_cache.salvar(llm, prompt, traducao)
    consulta = _restaurar_codigo(traducao, trechos)
    print(f"  🌐 Consulta da busca em inglês: {consulta[:120]!r}")
    return consulta, True
