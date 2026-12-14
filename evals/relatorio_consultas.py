"""Quais classes o modelo mais consulta pelas ferramentas (pipeline/consultas.py).

Le o uso real (logs/interacoes.jsonl) e, se pedido, rodadas de eval
(logs/eval_integracoes_*.json), conta as classes consultadas e marca as que
nao tem card em wiki_neopz/wiki/classes/ e as que nao existem no NeoPZ. Essa
lista e o candidato natural ao proximo lote de cards.

Uso:
    uv run evals/relatorio_consultas.py                       # so o uso real
    uv run evals/relatorio_consultas.py logs/eval_integracoes_reserva_rag_*.json
"""
import collections
import json
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
_CHAMADA = re.compile(r"^(\w+)\((\w+)")


def consultas_dos_registros(registros: list) -> list:
    """(ferramenta, classe) de cada consulta registrada."""
    saida = []
    for r in registros:
        for c in r.get("consultas_detalhe") or []:
            m = _CHAMADA.match(c)
            if m:
                saida.append((m.group(1), m.group(2)))
    return saida


def resumir(consultas: list, cards: set, classes_neopz: set) -> list:
    """[(classe, vezes, tem_card, existe)], mais consultadas primeiro."""
    contagem = collections.Counter(classe for _, classe in consultas)
    return [(c, n, c in cards, c in classes_neopz) for c, n in contagem.most_common()]


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    registros = []
    log = RAIZ / "logs" / "interacoes.jsonl"
    if log.exists():
        registros += [json.loads(linha) for linha in log.read_text(encoding="utf-8").splitlines() if linha.strip()]
    for arq in argv:
        registros += json.loads(Path(arq).read_text(encoding="utf-8")).get("casos", [])
    consultas = consultas_dos_registros(registros)
    cards = {p.stem for p in (RAIZ / "wiki_neopz" / "wiki" / "classes").glob("*.md")}
    idx = RAIZ / "header_index" / "class_header_index.json"
    classes_neopz = set(json.loads(idx.read_text(encoding="utf-8"))) if idx.exists() else set()
    print(f"{len(consultas)} consultas em {len(registros)} respostas")
    for classe, n, tem_card, existe in resumir(consultas, cards, classes_neopz):
        marca = "" if tem_card else ("  <- sem card" if existe else "  <- nao existe no NeoPZ")
        print(f"{n:4d}  {classe}{marca}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
