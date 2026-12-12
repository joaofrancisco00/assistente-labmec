"""
Teste só da busca: a informação certa chega ao contexto do modelo?

Para cada pergunta das antigas e da validação há um gabarito com os fatos
(classes, métodos, membros) que a resposta certa precisa. O teste roda
`_recuperar_contexto` como o pipeline faz e confere se cada fato aparece no
texto que iria para o prompt. Não chama o LLM: é determinístico, leva
minutos e não gasta a chave, então dá para comparar ajustes da busca
(tamanho do contexto, reranker) sem o ruído das respostas.

A reserva fica de fora de propósito: ajustar a busca olhando para ela
estragaria a única nota independente.

Cada fato é uma regex; alternativas separadas por "|" valem igualmente.
Todos os nomes foram conferidos no fonte do NeoPZ (base_de_dados/neopz)
ou na wiki.

Uso:
  uv run evals/eval_busca.py
  uv run evals/eval_busca.py --k-headers 8 --k-examples 6 --k-wiki 5
  uv run evals/eval_busca.py --reranker BAAI/bge-reranker-base
  uv run evals/eval_busca.py --casos v_bignumber,t_timer -v
  uv run evals/eval_busca.py --idioma en      # todas as perguntas em ingles
  uv run evals/eval_busca.py --idioma pt      # todas em portugues

--idioma usa evals/traducoes_busca.json: cada pergunta do gabarito escrita nas
duas linguas (a original e uma traducao feita a mao). "en" simula a rota de
traduzir a pergunta antes da busca; "pt" mede a busca com usuarios que
escrevem em portugues, com 60 perguntas em vez das 6 originais.

Cada fato que falta e classificado pela causa:
  fora_do_indice  nenhum documento do indice tem o fato;
  nao_recuperado  esta no indice, mas nao entre os candidatos da busca vetorial;
  cortado         estava entre os candidatos e caiu no rerank (corte de score ou K).
"""
import argparse
import datetime
import statistics
import json
import re
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

# Gabarito: caso -> fatos que o contexto precisa trazer.
# Casos sem fato do NeoPZ verificável (só bibliotecas externas ou "depende")
# ficam fora.
GABARITO = {
    # ── Antigas: integrações e programas ─────────────────────────────────
    "gmsh_api":               [r"SetDimNamePhysical", r"TPZGmshReader"],
    "json_problem_data":      [r"TPZDarcyFlow"],
    "metis_renumeracao":      [r"RenumType"],
    "solver_mkl_mumps":       [r"TPZSSpStructMatrix|TPZSpStructMatrix"],
    "autovalores_lapack":     [r"TPZLapackEigenSolver", r"SetAsGeneralised"],
    "pyvista_vtk":            [r"TPZVTKGenerator"],
    "gmsh_em_memoria":        [r"TPZGeoMeshBuilder", r"BuildConnectivity"],
    "json_com_comentarios":   [r"ignore_comments"],
    "eigen_esparso_neopz":    [r"TPZSSpStructMatrix"],
    "material_multifisico":   [r"TPZMatCombinedSpacesT", r"fVecShapeIndex|fDeformedDirections",
                               r"FillDataRequirements"],
    "laco_tempo_newton":      [r"TPZMatWithMem", r"SetUpdateMem", r"LoadSolution"],
    "convergencia_analitica": [r"TLaplaceExample1", r"PostProcessError", r"ExactSolution"],
    "refinamento_refpattern": [r"gRefDBase|InitializeUniformRefPattern", r"Divide"],
    # ── Antigas: teoria e trechos ────────────────────────────────────────
    "t_eigen_no_neopz":       [r"USING_EIGEN", r"TPZEigenSparseMatrix|TPZSSpStructMatrix"],
    "t_eigen_nao_simetrica":  [r"TPZSSpStructMatrix", r"TPZSYsmpMatrix"],
    "t_json_comentarios":     [r"ignore_comments"],
    "t_gmsh_memoria":         [r"TPZGeoMeshBuilder", r"BuildConnectivity"],
    "t_datavec_hdiv":         [r"fVecShapeIndex|fDeformedDirections"],
    "t_solver_misto":         [r"ELDLt|ELU"],
    "t_newton_incremento":    [r"LoadSolution"],
    "t_memoria_tempo":        [r"TPZMatWithMem", r"SetUpdateMem"],
    "t_skyline_nsym_newton":  [r"SetIsDecomposed"],
    "t_erros_poisson":        [r"NEvalErrors|::Errors\b|void Errors\("],
    "t_sign_convention":      [r"fSignConvention"],
    "t_refpattern":           [r"InitializeUniformRefPattern|InitializeAllUniformRefPatterns|gRefDBase"],
    "t_nos_pendentes":        [r"RestrainSide"],
    "t_logger":               [r"TPZLogger", r"PZ_LOG"],
    "t_fnmatrix":             [r"TPZFNMatrix"],
    "t_timer":                [r"TPZSimpleTimer", r"ReturnTimeDouble"],
    "c_logger_portatil":      [r"TPZLogger", r"PZ_LOG"],
    "c_timer":                [r"TPZSimpleTimer", r"ReturnTimeDouble"],
    "sem_wrapper_gmsh":       [r"TPZGmshReader"],
    # ── Validação ────────────────────────────────────────────────────────
    "v_bignumber":            [r"SetBigNumber", r"fBigNumber"],
    "v_tipos_bc":             [r"ContributeBC", r"val2|Val2"],
    "v_variaveis_darcy_misto": [r"VariableIndex", r"\"Flux\"", r"\"Pressure\""],
    "v_solucao_no_ponto":     [r"FindElement"],
    "v_solucao_zero":         [r"SetForcingFunction", r"InsertMaterialObject"],
    "v_erro_include_poisson": [r"TPZMatPoisson\.h"],
    "v_erro_createbc_val2":   [r"CreateBC", r"TPZManVector|TPZVec<STATE>"],
    "v_hcurl":                [r"SetAllCreateFunctionsHCurl"],
    "v_condensacao":          [r"SetShouldCondense|TPZCondensedCompEl"],
    "v_nao_simetrico":        [r"TPZSkylineNSymStructMatrix|TPZFStructMatrix|TPZSpStructMatrix", r"\bELU\b"],
    "v_elasticidade3d_bc":    [r"TPZElasticity3D"],
    "v_ordem_integracao":     [r"IntegrationRuleOrder", r"SetForcingFunction"],
    "v_hp":                   [r"PRefine"],
    "v_neumann_puro":         [r"ELDLt|\bELU\b"],
    "v_vtk_passos":           [r"SetStep"],
    "v_malha_1d":             [r"TPZGeoLinear|CreateGeoMesh1D", r"TPZMatPoisson"],
    "v_elasticidade_3d":      [r"TPZElasticity3D", r"CreateGeoMeshOnGrid|TPZGenGrid3D"],
    "v_placa_tracao":         [r"TPZElasticity2D", r"CreateBC"],
    "v_cg_jacobi":            [r"SetCG", r"SetJacobi"],
    "v_funcao_solucao_ponto": [r"FindElement", r"Solution"],
    "v_ordem_por_elemento":   [r"PRefine", r"ExpandSolution"],
    "v_darcy_misto_condensado": [r"TPZHDivApproxCreator", r"TPZMixedDarcyFlow", r"SetShouldCondense"],
    "v_conveccao_difusao":    [r"TPZMatBase|TPZMatSingleSpaceT",
                               r"TPZSkylineNSymStructMatrix|TPZFStructMatrix|TPZSpStructMatrix"],
    "v_corrigir_bc_esquecida": [r"InsertMaterialObject", r"AutoBuild"],
    "v_erro_l2_lambda":       [r"PostProcessError|EvaluateError", r"SetExactSol|ExactSol"],
    "v_vtk_por_passo":        [r"TPZVTKGenerator", r"SetStep"],
    "v_dominio_l":            [r"CreateGeoElement|TPZGeoElRefPattern", r"BuildConnectivity"],
    "v_bignumber_codigo":     [r"SetBigNumber"],
}


def _argumentos():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--k-headers", type=int)
    p.add_argument("--k-examples", type=int)
    p.add_argument("--k-wiki", type=int)
    p.add_argument("--reranker", help="outro Cross-Encoder do Hugging Face")
    p.add_argument("--min-headers", type=float, help="corte de score do rerank (headers)")
    p.add_argument("--min-examples", type=float, help="corte de score do rerank (exemplos)")
    p.add_argument("--min-wiki", type=float, help="corte de score do rerank (wiki)")
    p.add_argument("--sem-corte", action="store_true", help="desliga os tres cortes de score")
    p.add_argument("--idioma", choices=["original", "pt", "en"], default="original",
                   help="lingua das perguntas (ver evals/traducoes_busca.json)")
    p.add_argument("--traduzir", action="store_true",
                   help="passa a pergunta por pipeline/traducao.py como o pipeline faz (chama o LLM "
                        "uma vez por pergunta em portugues, modo rapido)")
    p.add_argument("--casos", help="lista separada por vírgula")
    p.add_argument("--rotulo", default="", help="nome curto da variação, vai no arquivo salvo")
    p.add_argument("-v", "--verboso", action="store_true", help="mostra as fontes de cada caso")
    return p.parse_args()


def _carregar_casos() -> list:
    sys.path.insert(0, str(RAIZ / "evals"))
    from casos_validacao import CASOS_VALIDACAO
    from eval_integracoes import CASOS
    casos = [dict(c, grupo="antigas") for c in CASOS] + \
            [dict(c, grupo="validacao") for c in CASOS_VALIDACAO]
    return [c for c in casos if c["nome"] in GABARITO]


def _aplicar_variacao(args):
    """Troca os parâmetros da busca no módulo (o pipeline lê dali)."""
    from pipeline import retrieval
    if args.k_headers:
        retrieval.K_HEADERS = args.k_headers
    if args.k_examples:
        retrieval.K_EXAMPLES = args.k_examples
    if args.k_wiki:
        retrieval.K_WIKI = args.k_wiki
    if args.reranker:
        retrieval.RERANKER_MODEL = args.reranker
        retrieval._reranker_cache = None
        # Os bge aplicam sigmoide (score 0..1); o ms-marco devolve logits, e os
        # cortes do config.py estao nessa escala. Pedir logits deixa os scores
        # comparaveis em forma (nao em valor: cada modelo pede seus cortes).
        import torch
        from sentence_transformers import CrossEncoder
        retrieval._reranker_cache = retrieval._RerankerOrdenado(
            CrossEncoder(args.reranker, max_length=512, activation_fn=torch.nn.Identity()))
    sem = -float("inf") if args.sem_corte else None
    for nome, valor in (("RERANK_MIN_HEADERS", args.min_headers), ("RERANK_MIN_EXAMPLES", args.min_examples),
                        ("RERANK_MIN_WIKI", args.min_wiki)):
        valor = sem if sem is not None else valor
        if valor is not None:
            setattr(retrieval, nome, valor)
    return {
        "k_headers": retrieval.K_HEADERS, "k_examples": retrieval.K_EXAMPLES,
        "k_wiki": retrieval.K_WIKI, "reranker": retrieval.RERANKER_MODEL,
        "min_headers": retrieval.RERANK_MIN_HEADERS, "min_examples": retrieval.RERANK_MIN_EXAMPLES,
        "min_wiki": retrieval.RERANK_MIN_WIKI, "idioma": args.idioma,
    }


def _espiar_rerank():
    """Guarda os candidatos que chegam ao rerank e os scores dados a eles,
    para saber se um fato que falta foi cortado ali ou nem chegou."""
    from pipeline import retrieval
    vistos = []
    original = retrieval._rerank_docs

    def espiao(pergunta, docs, *a, **k):
        saida = original(pergunta, docs, *a, **k)
        vistos.extend((d.page_content, d.metadata.get("rerank_score")) for d in docs)
        return saida
    retrieval._rerank_docs = espiao
    return vistos


def _causa(padrao: str, candidatos: list, indice: list) -> str:
    rx = re.compile(padrao)
    if any(rx.search(texto) for texto, _ in candidatos):
        return "cortado"
    if any(rx.search(texto) for texto in indice):
        return "nao_recuperado"
    return "fora_do_indice"


def _onde_aparece(padrao: str, partes: dict) -> list:
    rx = re.compile(padrao)
    return [nome for nome, texto in partes.items() if rx.search(texto)]


def main():
    args = _argumentos()
    from langchain_core.documents import Document  # noqa: F401  (garante a dependência)
    from pipeline.config import EMBED_MODEL, HuggingFaceEmbeddings
    from pipeline.loader import _carregar_bancos
    from pipeline.prompt import _formatar_contexto
    from pipeline.retrieval import _pergunta_e_explicativa, _recuperar_contexto

    variacao = _aplicar_variacao(args)
    vistos = _espiar_rerank()
    traducoes = json.loads((RAIZ / "evals" / "traducoes_busca.json").read_text(encoding="utf-8"))
    embeddings = HuggingFaceEmbeddings(model_name=EMBED_MODEL,
                                       encode_kwargs={"normalize_embeddings": True})
    headers_db, examples_db, wiki_db = _carregar_bancos(embeddings)
    indice = [d for db in (headers_db, examples_db, wiki_db) if db is not None for d in db._documentos]
    from pipeline.retrieval import _get_reranker
    _get_reranker()  # carrega antes, para o tempo por consulta nao incluir o load
    from pipeline.traducao import consulta_para_busca, parece_portugues
    llm = None
    if args.traduzir:
        from pipeline import obter_llm
        llm = obter_llm()
    variacao["traduzir"] = args.traduzir

    casos = _carregar_casos()
    if args.casos:
        nomes = set(args.casos.split(","))
        casos = [c for c in casos if c["nome"] in nomes]

    resultados = []
    for caso in casos:
        trad = traducoes[caso["nome"]]
        idioma = trad["idioma_original"] if args.idioma == "original" else args.idioma
        pergunta = caso["pergunta"] if args.idioma == "original" else trad[args.idioma]
        vistos.clear()
        t0 = time.monotonic()
        consulta, cortes = pergunta, True
        if llm is not None:
            consulta, traduzida = consulta_para_busca(pergunta, llm)
            cortes = traduzida or not parece_portugues(consulta)
        h, e, w, _ = _recuperar_contexto(consulta, headers_db, examples_db, wiki_db,
                                         explicativa=_pergunta_e_explicativa(pergunta), cortes=cortes)
        tempo = time.monotonic() - t0
        partes = {"headers": _formatar_contexto(h, [], []),
                  "exemplos": _formatar_contexto([], e, []),
                  "wiki": _formatar_contexto([], [], w)}
        fatos = [{"fato": f, "onde": _onde_aparece(f, partes)} for f in GABARITO[caso["nome"]]]
        for f in fatos:
            if not f["onde"]:
                f["causa"] = _causa(f["fato"], vistos, indice)
            # melhor score de rerank entre os candidatos que trazem o fato (para calibrar cortes)
            rx = re.compile(f["fato"])
            sc = [s for texto, s in vistos if s is not None and rx.search(texto)]
            f["melhor_score"] = round(max(sc), 3) if sc else None
        achados = sum(bool(f["onde"]) for f in fatos)
        resultados.append({
            "caso": caso["nome"], "grupo": caso["grupo"], "idioma": idioma, "tipo": caso.get("tipo") or ("programa" if caso.get("programa") else "codigo"),
            "fatos": fatos, "achados": achados, "total": len(fatos),
            "contexto_chars": sum(len(t) for t in partes.values()),
            "scores_candidatos": sorted((round(s, 3) for _, s in vistos if s is not None), reverse=True),
            "tempo_s": round(tempo, 2),
            "fontes": [Path(d.metadata.get("source", "?")).name for d in h + e + w],
        })
        marca = "✅" if achados == len(fatos) else ("🟡" if achados else "❌")
        faltam = [f"{f['fato']} ({f['causa']})" for f in fatos if not f["onde"]]
        print(f"{marca} {caso['nome']:28s} {idioma} {achados}/{len(fatos)}"
              + (f"   faltam: {', '.join(faltam)}" if faltam else ""))
        if args.verboso:
            print("     fontes:", ", ".join(resultados[-1]["fontes"]))

    tot_f = sum(r["total"] for r in resultados)
    tot_a = sum(r["achados"] for r in resultados)
    completos = sum(r["achados"] == r["total"] for r in resultados)
    chars = sum(r["contexto_chars"] for r in resultados) / max(len(resultados), 1)
    print("\n" + "=" * 60)
    print(f"  Variação: {variacao}")
    print(f"  Fatos no contexto: {tot_a}/{tot_f} ({100 * tot_a / max(tot_f, 1):.0f}%)")
    print(f"  Casos completos:   {completos}/{len(resultados)}")
    for grupo in ("antigas", "validacao"):
        for tipo in ("teoria", "codigo", "programa"):
            sel = [r for r in resultados if r["grupo"] == grupo and r["tipo"] == tipo]
            if sel:
                a, t = sum(r["achados"] for r in sel), sum(r["total"] for r in sel)
                print(f"    {grupo:9s} {tipo:8s} {a}/{t} fatos")
    for idioma in ("pt", "en"):
        sel = [r for r in resultados if r["idioma"] == idioma]
        if sel:
            a, t = sum(r["achados"] for r in sel), sum(r["total"] for r in sel)
            print(f"    perguntas {idioma}: {a}/{t} fatos, {sum(r['achados'] == r['total'] for r in sel)}/{len(sel)} casos completos")
    causas = {}
    for r in resultados:
        for f in r["fatos"]:
            if not f["onde"]:
                causas[f["causa"]] = causas.get(f["causa"], 0) + 1
    print(f"  Fatos que faltam, por causa: {causas}")
    print(f"  Contexto médio:    {chars / 1000:.1f} mil caracteres (~{chars / 4000:.1f} mil tokens)")
    tempos = [r["tempo_s"] for r in resultados]
    if tempos:
        print(f"  Tempo por consulta: média {statistics.mean(tempos):.2f} s, mediana {statistics.median(tempos):.2f} s, "
              f"máx {max(tempos):.2f} s")
    print("=" * 60)

    pasta = RAIZ / "logs"
    pasta.mkdir(exist_ok=True)
    quando = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    rotulo = f"_{args.rotulo}" if args.rotulo else ""
    saida = pasta / f"eval_busca{rotulo}_{quando}.json"
    saida.write_text(json.dumps({"quando": quando, "variacao": variacao, "fatos_ok": tot_a,
                                 "fatos_total": tot_f, "casos_completos": completos, "causas": causas,
                                 "contexto_medio_chars": round(chars), "tempo_mediano_s": statistics.median(tempos) if tempos else None,
                                 "resultados": resultados}, ensure_ascii=False, indent=1),
                     encoding="utf-8")
    print(f"Salvo em {saida}")


if __name__ == "__main__":
    main()
