"""Consulta ao NeoPZ pelo proprio modelo (function calling).

Ligada por padrao (CONSULTA_FERRAMENTAS=0 desliga); so vale para modelos
ChatOpenAI (NVIDIA/OpenAI). Medido nos 30 casos de programa do ineditas2 e da
reserva: compila 24 -> 28 e roda 19 -> 22 de 30, tempo medio 79 -> 86 s.
O modelo recebe tres ferramentas que respondem a
partir dos indices locais (sem LLM): os metodos de uma classe com as
assinaturas (heranca incluida), a assinatura de um metodo e o card da wiki.
Ele pode chamar ate CONSULTA_MAX_CHAMADAS vezes antes de escrever a resposta;
o resultado de cada chamada volta como ToolMessage e a ultima mensagem sem
chamada e a resposta.
"""
import difflib
import os
import re
import time

from .retrieval import _buscar_cards

INSTRUCAO_FERRAMENTAS = (
    "\n\nNEOPZ LOOKUP TOOLS: before writing code you may call `listar_metodos(classe)` "
    "(public methods of a NeoPZ class with exact signatures, inherited ones included), "
    "`assinatura(classe, metodo)` (exact signatures of one method, or the closest real names "
    "if it does not exist) and `buscar_card(classe)` (the API card with usage notes). "
    "Use them for any method or constructor you are not sure about, at most {max} calls, "
    "then write the final answer (do not mention the tools in it)."
)

_NOME_BASE_RE = re.compile(r"^\s*(?:[\w:]+::)?(\w+)")


def consulta_ativa() -> bool:
    return os.environ.get("CONSULTA_FERRAMENTAS", "1").strip().lower() not in ("0", "false", "no", "nao")


def max_chamadas() -> int:
    return int(os.environ.get("CONSULTA_MAX_CHAMADAS", "6"))


def _ancestrais(classe: str, heranca: dict) -> list:
    """Classe e suas bases, na ordem de busca em largura, sem repetir."""
    ordem, fila = [], [classe]
    while fila:
        c = fila.pop(0)
        m = _NOME_BASE_RE.match(c or "")
        c = m.group(1) if m else c
        if not c or c in ordem:
            continue
        ordem.append(c)
        fila.extend(heranca.get(c, []) or [])
    return ordem


def _sugestoes(nome: str, universo, n: int = 3) -> str:
    perto = difflib.get_close_matches(nome, list(universo), n=n, cutoff=0.6)
    return f" Closest real names: {', '.join(perto)}." if perto else ""


def listar_metodos(classe: str, metodos_idx: dict, heranca: dict, limite: int = 150) -> str:
    if classe not in metodos_idx and classe not in heranca:
        return f"Class {classe} does NOT exist in NeoPZ.{_sugestoes(classe, metodos_idx)}"
    linhas, vistos = [], set()
    for dono in _ancestrais(classe, heranca):
        for nome, info in sorted((metodos_idx.get(dono) or {}).items()):
            for sig in info.get("sigs", []):
                if not sig.startswith(nome + "(") or sig in vistos:
                    continue
                vistos.add(sig)
                linhas.append(f"{dono}::{sig}" if dono != classe else sig)
    if not linhas:
        return f"No public methods indexed for {classe}."
    corte = "" if len(linhas) <= limite else f"\n... ({len(linhas) - limite} more; ask assinatura for one method)"
    return f"Public methods of {classe} (inherited ones prefixed by the base class):\n" + "\n".join(linhas[:limite]) + corte


def assinatura(classe: str, metodo: str, metodos_idx: dict, heranca: dict) -> str:
    if classe not in metodos_idx and classe not in heranca:
        return f"Class {classe} does NOT exist in NeoPZ.{_sugestoes(classe, metodos_idx)}"
    todos = {}
    for dono in _ancestrais(classe, heranca):
        for nome, info in (metodos_idx.get(dono) or {}).items():
            todos.setdefault(nome, []).extend(
                f"{dono}::{s}" for s in info.get("sigs", []) if s.startswith(nome + "("))
    if todos.get(metodo):
        return "\n".join(dict.fromkeys(todos[metodo]))
    return f"{classe}::{metodo} does NOT exist (also not in its base classes).{_sugestoes(metodo, todos)}"


def buscar_card(classe: str, wiki_db) -> str:
    if wiki_db is None:
        return "Wiki unavailable."
    cards = _buscar_cards(wiki_db, [classe], limite=1)
    if not cards:
        return f"There is no API card for {classe}; use listar_metodos({classe})."
    return cards[0].page_content


def criar_ferramentas(metodos_idx: dict, heranca: dict, wiki_db) -> list:
    from langchain_core.tools import tool

    @tool("listar_metodos")
    def _listar(classe: str) -> str:
        """List the public methods of a NeoPZ class with their exact signatures (inherited ones included)."""
        return listar_metodos(classe.strip(), metodos_idx, heranca)

    @tool("assinatura")
    def _assinatura(classe: str, metodo: str) -> str:
        """Exact signatures of one method of a NeoPZ class (searching its base classes too)."""
        return assinatura(classe.strip(), metodo.strip(), metodos_idx, heranca)

    @tool("buscar_card")
    def _card(classe: str) -> str:
        """The API card of a NeoPZ class: include, public methods and usage notes."""
        return buscar_card(classe.strip(), wiki_db)

    return [_listar, _assinatura, _card]


def _texto(conteudo) -> str:
    if isinstance(conteudo, list):
        return "".join(p.get("text", "") if isinstance(p, dict) else str(p) for p in conteudo)
    return str(conteudo or "")


def gerar_com_consultas(llm, payload, ferramentas: list, limite_chamadas: int,
                        limite_s: float, log=print) -> tuple:
    """Laço de function calling. Devolve (resposta, chamadas feitas).

    Passado o limite de chamadas ou de tempo, pede a resposta final sem
    ferramentas. As chamadas sao registradas como (nome, argumentos).
    """
    from langchain_core.messages import ToolMessage

    por_nome = {f.name: f for f in ferramentas}
    msgs = list(payload) if isinstance(payload, list) else [("human", payload)]
    com_tools = llm.bind_tools(ferramentas)
    sem_tools = llm.bind_tools(ferramentas, tool_choice="none")
    chamadas, t0 = [], time.monotonic()
    while True:
        esgotou = len(chamadas) >= limite_chamadas or time.monotonic() - t0 > limite_s
        if esgotou and chamadas:
            msgs.append(("human", "Lookup limit reached: write the final answer now, without calling tools."))
        ret = (sem_tools if esgotou else com_tools).invoke(msgs)
        pedidos = [] if esgotou else (getattr(ret, "tool_calls", None) or [])
        if not pedidos:
            return _texto(ret.content), chamadas
        msgs.append(ret)
        for pedido in pedidos:
            nome, args = pedido.get("name"), pedido.get("args") or {}
            chamadas.append((nome, args))
            ferramenta = por_nome.get(nome)
            try:
                saida = ferramenta.invoke(args) if ferramenta else f"Unknown tool {nome}."
            except Exception as e:  # argumentos invalidos voltam como texto
                saida = f"Tool error: {e}"
            log(f"  🔎 Consulta {len(chamadas)}: {nome}({', '.join(str(v) for v in args.values())})")
            msgs.append(ToolMessage(str(saida), tool_call_id=pedido.get("id") or nome))
