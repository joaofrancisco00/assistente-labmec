"""Fila de revisao a partir do uso real do app.

Junta logs/interacoes.jsonl (cada resposta do app) com logs/feedback.jsonl
(votos 👍/👎 e comentarios) e separa dois tipos de candidato:

- receita: compilou + executou + 👍 (programa que pode virar receita);
- teste:   👎 com comentario (erro que pode virar caso de teste ou regra).

O texto e anonimizado (sem caminhos locais nem e-mails) e as perguntas
repetidas sao agrupadas. Nada entra na wiki por aqui: um item so vira
rascunho depois de aprovado por uma pessoa, e o rascunho de receita fica em
reference_solutions/rascunho_*/ (precisa compilar e rodar) com o .md em
evals/curadoria/fila_revisao/rascunhos/, fora da wiki.

Uso:
    uv run evals/fila_revisao.py montar [--interacoes logs/interacoes.jsonl] [--feedback logs/feedback.jsonl]
    uv run evals/fila_revisao.py decidir <id> aprovar|rejeitar [--nota "..."]
    uv run evals/fila_revisao.py decidir --arquivo decisoes.json   (exportado pela pagina)
    uv run evals/fila_revisao.py promover <id> [--sem-executar]
    uv run evals/fila_revisao.py memorizar <id>   (depois: uv run indexer_wiki.py)

memorizar: a resposta aprovada (tipo receita) e compilada e rodada de novo;
so se rodar ela vai para memoria_aprovada/ e, depois de reindexar a wiki,
entra no contexto quando alguem fizer uma pergunta parecida
(pipeline/memoria.py).
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SAIDA_PADRAO = RAIZ / "evals" / "curadoria" / "fila_revisao"

_CAMINHO_WIN = re.compile(r"\b[A-Za-z]:[\\/](?:[^\s\"'`<>|]+)")
_CAMINHO_UNIX = re.compile(r"(?<![\w.])/(?:home|Users|root|mnt|tmp|var/folders)/[^\s\"'`<>|]*")
_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
_BLOCO_CPP = re.compile(r"```(?:cpp|c\+\+|cc)\s*\n(.*?)```", re.S)
_RODAPE = "\n\n---\n"


# ── Leitura ──────────────────────────────────────────────────────────────────

def ler_jsonl(caminho: Path) -> list:
    caminho = Path(caminho)
    if not caminho.exists():
        return []
    linhas = []
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha:
            continue
        try:
            linhas.append(json.loads(linha))
        except json.JSONDecodeError:
            continue
    return linhas


def anonimizar(texto: str) -> str:
    texto = _CAMINHO_WIN.sub("<path>", str(texto or ""))
    texto = _CAMINHO_UNIX.sub("<path>", texto)
    return _EMAIL.sub("<email>", texto)


def _normalizar_pergunta(pergunta: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", pergunta.lower()).split())


def _id_item(tipo: str, pergunta: str) -> str:
    return hashlib.sha1(f"{tipo}:{_normalizar_pergunta(pergunta)}".encode()).hexdigest()[:10]


def _nucleo(resposta: str) -> str:
    """Trecho da resposta do pipeline para achar o voto correspondente (o app
    acrescenta aviso, CMake e rodape em volta)."""
    return str(resposta or "").split(_RODAPE)[0].strip()[:300]


# ── Montagem da fila ────────────────────────────────────────────────────────

def votos_por_resposta(feedback: list) -> dict:
    """id da resposta → {gostou, resposta, comentarios}; o ultimo voto vale."""
    votos = {}
    for r in feedback:
        tipo = r.get("tipo", "voto")
        rid = r.get("id") or hashlib.sha1(str(r.get("resposta", "")).strip().encode()).hexdigest()[:12]
        v = votos.setdefault(rid, {"gostou": None, "resposta": "", "comentarios": [], "quando": ""})
        if tipo == "comentario":
            if r.get("comentario"):
                v["comentarios"].append(r["comentario"])
        else:
            v["gostou"] = bool(r.get("gostou"))
            v["resposta"] = r.get("resposta", "")
            v["quando"] = r.get("quando", "")
    return {k: v for k, v in votos.items() if v["gostou"] is not None}


def _interacao_do_voto(voto: dict, interacoes: list):
    for it in reversed(interacoes):
        nucleo = _nucleo(it.get("resposta", ""))
        if nucleo and nucleo in voto["resposta"]:
            return it
    return None


def montar_fila(interacoes: list, feedback: list, decisoes: dict = None) -> list:
    decisoes = decisoes or {}
    itens = {}
    for voto in votos_por_resposta(feedback).values():
        it = _interacao_do_voto(voto, interacoes)
        pergunta = (it or {}).get("pergunta", "")
        compilou = (it or {}).get("compilacao") == "ok"
        executou = (it or {}).get("execucao") == "ok"
        if voto["gostou"] and compilou and executou and _BLOCO_CPP.search(it.get("resposta", "")):
            tipo = "receita"
        elif not voto["gostou"] and voto["comentarios"]:
            tipo = "teste"
        else:
            continue
        resposta = (it or {}).get("resposta") or voto["resposta"].split(_RODAPE)[0]
        pergunta = pergunta or "(question not found in interacoes.jsonl)"
        iid = _id_item(tipo, pergunta)
        if iid in itens:   # pergunta repetida: guarda a mais recente
            itens[iid]["ocorrencias"] += 1
            itens[iid]["comentarios"] += [anonimizar(c) for c in voto["comentarios"]]
            if voto["quando"] < itens[iid]["quando"]:
                continue
        else:
            itens[iid] = {"ocorrencias": 1, "comentarios": [anonimizar(c) for c in voto["comentarios"]]}
        itens[iid].update({
            "id": iid,
            "tipo": tipo,
            "quando": voto["quando"],
            "pergunta": anonimizar(pergunta),
            "consulta_busca": anonimizar((it or {}).get("consulta_busca") or pergunta),
            "resposta": anonimizar(resposta),
            "compilacao": (it or {}).get("compilacao", "desconhecida"),
            "execucao": (it or {}).get("execucao", "desconhecida"),
            "erros_semanticos": [anonimizar(e) for e in (it or {}).get("erros_semanticos", [])],
        })
    fila = sorted(itens.values(), key=lambda i: (i["tipo"], i["quando"]), reverse=True)
    for item in fila:
        item["comentarios"] = list(dict.fromkeys(item["comentarios"]))
        dec = decisoes.get(item["id"], {})
        item["status"] = dec.get("status", "pendente")
        item["nota"] = dec.get("nota", "")
    return fila


# ── Saida (json, markdown, pagina) ──────────────────────────────────────────

def escrever_markdown(fila: list) -> str:
    linhas = ["# Review queue", "",
              f"{sum(i['tipo'] == 'receita' for i in fila)} recipe candidates, "
              f"{sum(i['tipo'] == 'teste' for i in fila)} test/rule candidates.", ""]
    for i in fila:
        linhas += [f"## [{i['status']}] {i['tipo']} `{i['id']}`", "",
                   f"**Question** ({i['ocorrencias']}x): {i['pergunta']}", ""]
        for c in i["comentarios"]:
            linhas.append(f"> 👎 {c}")
        linhas += ["", f"compile: {i['compilacao']}, run: {i['execucao']}", ""]
    return "\n".join(linhas) + "\n"


_PAGINA = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Review queue</title>
<style>
body{font-family:system-ui,sans-serif;max-width:960px;margin:2rem auto;padding:0 1rem;color:#1d2433}
.item{border:1px solid #d5d9e2;border-radius:8px;padding:1rem;margin:1rem 0}
.tipo{font-size:.8rem;text-transform:uppercase;letter-spacing:.05em;color:#5a6478}
.aprovado{border-color:#2f8f5b;background:#f1faf4}.rejeitado{border-color:#b54747;background:#fbf2f2;opacity:.75}
pre{background:#f5f6f8;padding:.6rem;overflow:auto;max-height:22rem;font-size:.8rem}
button{margin-right:.5rem;padding:.35rem .8rem;border-radius:6px;border:1px solid #9aa3b5;background:#fff;cursor:pointer}
blockquote{margin:.4rem 0;padding-left:.6rem;border-left:3px solid #b54747}
textarea{width:100%;height:6rem;font-family:monospace}
</style></head><body>
<h1>Review queue</h1>
<p>Approve or reject each candidate. Nothing reaches the wiki from this page: export the decisions,
then run <code>uv run evals/fila_revisao.py decidir --arquivo decisoes.json</code> and
<code>uv run evals/fila_revisao.py promover &lt;id&gt;</code> for an approved item.</p>
<p><button onclick="exportar()">Export decisions</button></p>
<textarea id="saida" readonly placeholder="decisoes.json appears here"></textarea>
<div id="itens"></div>
<script>
const FILA = __FILA__;
const dec = Object.fromEntries(FILA.map(i => [i.id, {status: i.status, nota: i.nota}]));
const esc = s => String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
function desenhar(){
  document.getElementById('itens').innerHTML = FILA.map(i => `
  <div class="item ${dec[i.id].status}" id="i-${i.id}">
    <div class="tipo">${i.tipo === 'receita' ? 'Recipe candidate' : 'Test / rule candidate'} · ${i.id} · ${dec[i.id].status}</div>
    <p><b>${esc(i.pergunta)}</b> ${i.ocorrencias > 1 ? '(' + i.ocorrencias + 'x)' : ''}</p>
    ${i.comentarios.map(c => `<blockquote>${esc(c)}</blockquote>`).join('')}
    <p>compile: ${esc(i.compilacao)} · run: ${esc(i.execucao)}</p>
    <details><summary>Answer</summary><pre>${esc(i.resposta)}</pre></details>
    <p><button onclick="decidir('${i.id}','aprovado')">Approve</button>
       <button onclick="decidir('${i.id}','rejeitado')">Reject</button>
       <button onclick="decidir('${i.id}','pendente')">Undo</button></p>
  </div>`).join('');
}
function decidir(id, status){ dec[id].status = status; desenhar(); }
function exportar(){ document.getElementById('saida').value = JSON.stringify(dec, null, 2); }
desenhar();
</script></body></html>
"""


def escrever_pagina(fila: list) -> str:
    dados = json.dumps(fila, ensure_ascii=False).replace("</", "<\\/")
    return _PAGINA.replace("__FILA__", dados)


def salvar(fila: list, saida: Path) -> None:
    saida.mkdir(parents=True, exist_ok=True)
    (saida / "fila.json").write_text(json.dumps(fila, ensure_ascii=False, indent=2), encoding="utf-8")
    (saida / "fila.md").write_text(escrever_markdown(fila), encoding="utf-8")
    (saida / "index.html").write_text(escrever_pagina(fila), encoding="utf-8")


# ── Decisoes e promocao ─────────────────────────────────────────────────────

def ler_decisoes(saida: Path) -> dict:
    arq = saida / "decisoes.json"
    return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {}


def gravar_decisao(saida: Path, iid: str, status: str, nota: str = "") -> dict:
    decisoes = ler_decisoes(saida)
    decisoes[iid] = {"status": status, "nota": nota}
    saida.mkdir(parents=True, exist_ok=True)
    (saida / "decisoes.json").write_text(json.dumps(decisoes, ensure_ascii=False, indent=2), encoding="utf-8")
    return decisoes


def _slug(texto: str) -> str:
    texto = re.sub(r"<(?:path|email)>", " ", texto.lower())
    palavras = re.findall(r"[a-z0-9]+", texto)[:6]
    return "_".join(palavras) or "item"


def rascunho_receita(item: dict) -> tuple:
    """(.cpp, .md) do rascunho; o .md repete o .cpp como as receitas da wiki."""
    blocos = _BLOCO_CPP.findall(item["resposta"])
    if not blocos:
        raise ValueError("the answer has no C++ block")
    cpp = max(blocos, key=len).rstrip() + "\n"
    md = (f"# Complete recipe (DRAFT, not reviewed): {item['pergunta']}\n\n"
          "Draft generated from an answer that compiled, ran and got a 👍 in the app.\n"
          "Before moving it to `wiki_neopz/wiki/flows/`: check the physics and the output\n"
          "against an analytic value, write the step-by-step and the common mistakes.\n\n"
          f"## Complete program\n\n```cpp\n{cpp}```\n")
    return cpp, md


def rascunho_caso(item: dict) -> str:
    caso = {
        "nome": f"f_{_slug(item['pergunta'])}",
        "pergunta": item["pergunta"],
        "comentario_do_usuario": item["comentarios"],
        "checks": {},
    }
    return ("# Rascunho de caso vindo de um 👎 no app. Preencha os checks (regex que a\n"
            "# resposta certa deve ter / nao ter) antes de mover para um conjunto de casos.\n"
            f"CASO = {json.dumps(caso, ensure_ascii=False, indent=4)}\n")


def promover(item: dict, saida: Path, executar: bool = True) -> dict:
    if item.get("status") != "aprovado":
        raise ValueError(f"item {item['id']} is '{item.get('status')}', not approved")
    rascunhos = saida / "rascunhos"
    rascunhos.mkdir(parents=True, exist_ok=True)
    slug = _slug(item["pergunta"])
    if item["tipo"] == "teste":
        arq = rascunhos / f"caso_{item['id']}.py"
        arq.write_text(rascunho_caso(item), encoding="utf-8")
        return {"arquivos": [str(arq)]}
    cpp, md = rascunho_receita(item)
    pasta = RAIZ / "reference_solutions" / f"rascunho_{slug}"
    pasta.mkdir(parents=True, exist_ok=True)
    arq_cpp = pasta / f"{slug}.cpp"
    arq_cpp.write_text(cpp, encoding="utf-8")
    arq_md = rascunhos / f"{slug}-complete-recipe.md"
    arq_md.write_text(md, encoding="utf-8")
    resultado = {"arquivos": [str(arq_cpp), str(arq_md)]}
    if executar:
        sys.path.insert(0, str(RAIZ))
        from pipeline.compilation import _compilar_codigo
        from pipeline.execucao import _executar_codigo
        bloco = f"```cpp\n{cpp}```"
        comp = _compilar_codigo(bloco)
        resultado["compilacao"] = comp["status"]
        resultado["erros"] = comp.get("erros", [])[:5]
        if comp["status"] == "ok":
            resultado["execucao"] = _executar_codigo(bloco)["status"]
    return resultado


def memorizar(item: dict, pasta: Path = None, verificar=None) -> dict:
    """Guarda uma resposta aprovada na memoria, se ela ainda compila e roda."""
    if item.get("status") != "aprovado":
        raise ValueError(f"item {item['id']} is '{item.get('status')}', not approved")
    if item.get("tipo") != "receita":
        raise ValueError(f"item {item['id']} is a {item.get('tipo')} candidate; only answers with a program are memorized")
    sys.path.insert(0, str(RAIZ))
    if verificar is None:
        from pipeline.compilation import _compilar_codigo
        from pipeline.execucao import _executar_codigo

        def verificar(resposta):
            comp = _compilar_codigo(resposta)
            if comp["status"] != "ok":
                return comp["status"], comp.get("erros", [])[:3]
            exe = _executar_codigo(resposta)
            return exe["status"], []
    status, erros = verificar(item["resposta"])
    if status != "ok":
        return {"memorizado": False, "status": status, "erros": erros}
    from pipeline.memoria import salvar_memoria
    arq = salvar_memoria(item["id"], item["pergunta"], item["resposta"],
                         item.get("consulta_busca"), pasta)
    return {"memorizado": True, "arquivo": str(arq)}


# ── CLI ─────────────────────────────────────────────────────────────────────

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--saida", type=Path, default=SAIDA_PADRAO)
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("montar")
    m.add_argument("--interacoes", type=Path, default=RAIZ / "logs" / "interacoes.jsonl")
    m.add_argument("--feedback", type=Path, default=RAIZ / "logs" / "feedback.jsonl")
    d = sub.add_parser("decidir")
    d.add_argument("id", nargs="?")
    d.add_argument("decisao", nargs="?", choices=["aprovar", "rejeitar", "pendente"])
    d.add_argument("--nota", default="")
    d.add_argument("--arquivo", type=Path)
    p = sub.add_parser("promover")
    p.add_argument("id")
    p.add_argument("--sem-executar", action="store_true")
    mem = sub.add_parser("memorizar")
    mem.add_argument("id")
    args = ap.parse_args(argv)

    if args.cmd == "montar":
        fila = montar_fila(ler_jsonl(args.interacoes), ler_jsonl(args.feedback), ler_decisoes(args.saida))
        salvar(fila, args.saida)
        print(f"{len(fila)} itens na fila → {args.saida / 'index.html'}")
        return 0

    if args.cmd == "decidir":
        status_de = {"aprovar": "aprovado", "rejeitar": "rejeitado", "pendente": "pendente"}
        if args.arquivo:
            importadas = json.loads(args.arquivo.read_text(encoding="utf-8"))
            for iid, dec in importadas.items():
                gravar_decisao(args.saida, iid, dec.get("status", "pendente"), dec.get("nota", ""))
            print(f"{len(importadas)} decisoes importadas")
        elif args.id and args.decisao:
            gravar_decisao(args.saida, args.id, status_de[args.decisao], args.nota)
            print(f"{args.id}: {status_de[args.decisao]}")
        else:
            ap.error("decidir: give <id> <aprovar|rejeitar> or --arquivo")
        fila_arq = args.saida / "fila.json"
        if fila_arq.exists():   # mantem a pagina em dia com as decisoes
            decisoes = ler_decisoes(args.saida)
            fila = json.loads(fila_arq.read_text(encoding="utf-8"))
            for item in fila:
                item.update(decisoes.get(item["id"], {}))
            salvar(fila, args.saida)
        return 0

    fila = json.loads((args.saida / "fila.json").read_text(encoding="utf-8"))
    item = next((i for i in fila if i["id"] == args.id), None)
    if item is None:
        print(f"id {args.id} nao esta na fila")
        return 1
    item.update(ler_decisoes(args.saida).get(item["id"], {}))
    try:
        if args.cmd == "memorizar":
            resultado = memorizar(item)
        else:
            resultado = promover(item, args.saida, executar=not args.sem_executar)
    except ValueError as e:
        print(f"nao promovido: {e}")
        return 1
    print(json.dumps(resultado, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
