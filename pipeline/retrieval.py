import re
from pathlib import Path

from .config import (
    EXPANSAO_CONSULTA_DOMINIO,
    MAPA_INTENCAO_CLASSE,
    K_HEADERS,
    K_EXAMPLES,
    EXAMPLE_POOL_MULT,
    K_WIKI,
    K_WIKI_CONCEITOS,
    RERANKER_MODEL,
    RERANK_MIN_HEADERS,
    RERANK_MIN_EXAMPLES,
    RERANK_MIN_WIKI,
    RERANK_STRONG_RECIPE,
    RECEITA_EXPLICATIVA_MIN,
    RECEITA_CLASSE_RARA_MAX,
)
from .cpp_parser import find_tpz_classes_in_code
from .memoria import TIPO_MEMORIA, buscar_memoria, memoria_ativa

_reranker_cache = None
RERANK_BATCH = 8


class _RerankerOrdenado:
    """Cross-encoder que pontua os pares em lotes pequenos ordenados por
    tamanho do documento: menos padding, scores idênticos, devolvidos na
    ordem original. Medido em dez/2026 (49 perguntas): contexto escolhido
    idêntico, ~8% mais rápido. Truncar em 256 tokens ou quantizar em int8
    seria ~2x mais rápido, mas muda 30-70% dos documentos escolhidos — não
    adotado sem medir a qualidade das respostas."""

    def __init__(self, modelo):
        self.modelo = modelo

    def predict(self, pairs):
        ordem = sorted(range(len(pairs)), key=lambda i: len(pairs[i][1]))
        ordenados = self.modelo.predict([pairs[i] for i in ordem], batch_size=RERANK_BATCH)
        scores = [0.0] * len(pairs)
        for j, i in enumerate(ordem):
            scores[i] = float(ordenados[j])
        return scores


def _get_reranker():
    global _reranker_cache
    if _reranker_cache is None:
        # import tardio: sentence_transformers pesa ~5s para carregar e só é
        # necessária se o reranker for de fato usado
        from sentence_transformers import CrossEncoder
        print(f"  [Reranker] Carregando modelo Cross-Encoder ({RERANKER_MODEL})...")
        import logging
        logging.getLogger("sentence_transformers").setLevel(logging.WARNING)
        _reranker_cache = _RerankerOrdenado(CrossEncoder(RERANKER_MODEL, max_length=512))
    return _reranker_cache

def _rerank_docs(pergunta: str, docs: list, top_k: int,
                 min_score: float = None, rotulo: str = "docs") -> list:
    if not docs:
        return []
    try:
        reranker = _get_reranker()
        pairs = [[pergunta, d.page_content] for d in docs]
        scores = reranker.predict(pairs)
        for i, doc in enumerate(docs):
            doc.metadata["rerank_score"] = float(scores[i])

        scored_docs = list(zip(scores[:len(docs)], docs, strict=True))
        scored_docs.sort(key=lambda x: x[0], reverse=True)
        if min_score is not None:
            n_antes = len(scored_docs)
            scored_docs = [par for par in scored_docs if par[0] >= min_score]
            descartados = n_antes - len(scored_docs)
            if descartados:
                print(f"  📚 Contexto: {descartados} {rotulo} descartados (score < {min_score})")
        return [doc for score, doc in scored_docs[:top_k]]
    except Exception as e:
        print(f"  ⚠️ Erro no reranking: {e}. Usando ordem original.")
        return docs[:top_k]

_DIRS_LEGADO = ("needrefactor", "PerfTests")
_DIRS_NAO_API = ("UnitTest_PZ", "Publications", "PerfUtil")

_PERGUNTA_EXPLICATIVA_RE = re.compile(
    r'\b(what(\'s| is| are| does| do)|purpose of|explain|describe|how does|how do .+ work|'
    r'difference between|'
    r'o que (é|e|faz|são|sao)|para que serve|explique|explica|como funciona|'
    r'qual (a |é a |e a )?diferen[çc]a)\b', re.IGNORECASE)
_PEDIDO_DE_CODIGO_RE = re.compile(
    r'\b(code|program|write|implement|create|generate|solve|build|'
    r'(complete|full) example|'
    r'c[óo]digo|programa|escreva|implemente|crie|criar|gere|gerar|resolva|resolver|'
    r'monte|montar|exemplo completo)\b', re.IGNORECASE)

def _fora_da_api(source: str) -> str:
    partes = Path(source).parts
    if any(d in partes for d in _DIRS_LEGADO):
        return "legado"
    if any(d in partes for d in _DIRS_NAO_API):
        return "teste/benchmark"
    return ""

def _despriorizar_legado(docs: list) -> list:
    atuais, fora = [], []
    for doc in docs:
        (fora if _fora_da_api(doc.metadata.get("source", "") or "") else atuais).append(doc)
    return atuais + fora

def _pergunta_e_explicativa(pergunta: str) -> bool:
    return (bool(_PERGUNTA_EXPLICATIVA_RE.search(pergunta))
            and not _PEDIDO_DE_CODIGO_RE.search(pergunta))

def _pede_snippet_curto(pergunta: str) -> bool:
    return bool(re.search(r'\bsnippet\b', pergunta, re.IGNORECASE))

def _reservar_vagas_conceitos(docs: list, k: int, reservadas: int) -> list:
    alta = [d for d in docs if d.metadata.get("prioridade") == "alta"]
    media = [d for d in docs if d.metadata.get("prioridade") != "alta"]
    docs_priorizados = alta + media

    if reservadas <= 0:
        return docs_priorizados[:k]

    nao_receitas = [d for d in docs_priorizados if d.metadata.get("tipo") != "doc_fluxo"]
    escolhidos = nao_receitas[:reservadas]
    vistos = {d.page_content for d in escolhidos}
    for doc in docs_priorizados:
        if len(escolhidos) >= k:
            break
        if doc.page_content not in vistos:
            vistos.add(doc.page_content)
            escolhidos.append(doc)
    return escolhidos[:k]

def _dedup_docs(docs: list) -> list:
    vistos, unicos = set(), []
    for doc in docs:
        if doc.page_content not in vistos:
            vistos.add(doc.page_content)
            unicos.append(doc)
    return unicos

def _boost_por_classe(docs: list, classes_citadas: set, metadata_key: str) -> list:
    if not classes_citadas:
        return docs
    boost, resto = [], []
    for doc in docs:
        valor = doc.metadata.get(metadata_key, "") or ""
        partes = {c.strip() for c in valor.split(",") if c.strip()}
        if partes & classes_citadas:
            boost.append(doc)
        else:
            resto.append(doc)
    return boost + resto

def _buscar_declaracoes_por_classe(headers_db, pergunta: str, classes, limite: int) -> list:
    docs = []
    lista = classes if isinstance(classes, list) else sorted(classes)
    for classe in lista:
        if len(docs) >= limite:
            break
        try:
            hits = headers_db.similarity_search(pergunta, k=1, filter={"classe": classe})
        except Exception:
            hits = []
        if hits:
            docs.extend(hits[:limite - len(docs)])
    return docs

def _buscar_declaracoes_por_nome(headers_db, nomes: set, limite: int) -> list:
    docs = []
    for nome in sorted(nomes):
        if len(docs) >= limite:
            break
        declaracao = re.compile(
            rf"\b(?:enum(?:\s+class)?|class|struct|namespace|typedef[^;]*|using)\s+{re.escape(nome)}\b")
        try:
            hits = headers_db.similarity_search(nome, k=5)
        except Exception:
            hits = []
        docs.extend(next(([d] for d in hits if declaracao.search(d.page_content)), []))
    return docs

def _card_e_da_classe(doc, classe: str) -> bool:
    """Confere se um `doc_card` documenta a própria `classe` (pelo nome do
    arquivo `<Classe>.md`), e não apenas outra classe que a cita em um
    parâmetro de método (ex.: `TPZCompMeshTools.md` citando `TPZCompMesh*`)."""
    source = doc.metadata.get("source", "") or ""
    if source:
        return Path(source).stem == classe
    usadas = {c.strip() for c in (doc.metadata.get("classes_usadas", "") or "").split(",") if c.strip()}
    return classe in usadas


def _buscar_cards(wiki_db, classes_citadas, limite: int = K_WIKI) -> list:
    """Cards de API (tipo 'doc_card') garantidos quando a pergunta cita a
    classe pelo nome — o equivalente wiki dos `garantidos` dos headers. O hit
    só é aceito se o próprio card for da classe pedida, filtrando falsos
    positivos da busca por similaridade. Não contam no K_WIKI."""
    docs = []
    lista = classes_citadas if isinstance(classes_citadas, list) else sorted(classes_citadas)
    for classe in lista:
        if len(docs) >= limite:
            break
        try:
            hits = wiki_db.similarity_search(classe, k=5, filter={"tipo": "doc_card"})
        except Exception:
            hits = []
        match = next((d for d in hits if _card_e_da_classe(d, classe)), None)
        if match is not None:
            docs.append(match)
    return docs

def _classes_usadas(doc) -> set:
    return {c.strip() for c in (doc.metadata.get("classes_usadas", "") or "").split(",") if c.strip()}

def _receita_da_classe_rara(wiki_db, pergunta: str, classes_na_pergunta: set) -> list:
    """Receita garantida quando a pergunta cita pelo nome uma classe que só
    aparece em 1–2 receitas (ex.: TPZLapackEigenSolver). Essa receita é a
    única fonte com o fluxo de uso da classe, mas pode ficar fora do pool da
    busca por similaridade quando a pergunta fala mais do problema (Laplaciano,
    quadrado unitário) do que da classe. Classes comuns (TPZCompMesh, em 21
    receitas) não disparam nada. Entre as receitas donas, vence a do rerank."""
    if not classes_na_pergunta:
        return []
    try:
        receitas = wiki_db.similarity_search(pergunta, k=200, filter={"tipo": "doc_fluxo"})
    except Exception:
        return []
    donas = []
    for classe in sorted(classes_na_pergunta):
        com_a_classe = [d for d in receitas
                        if d.metadata.get("tipo") == "doc_fluxo" and classe in _classes_usadas(d)]
        if 0 < len(com_a_classe) <= RECEITA_CLASSE_RARA_MAX:
            donas.extend(com_a_classe)
    donas = _dedup_docs(donas)
    if len(donas) > 1:
        donas = _rerank_docs(pergunta, donas, 1, None, "receita da classe")
    return donas[:1]

def _classes_por_intencao(pergunta: str) -> set:
    """Classes sugeridas pela intenção da pergunta (MAPA_INTENCAO_CLASSE) —
    cobre o caso em que o usuário pede 'export to vtk' sem citar
    TPZVTKGenerator pelo nome (inclusive em consultas multi-turno separadas por \\n)."""
    classes = set()
    for kw, lista in MAPA_INTENCAO_CLASSE.items():
        if re.search(rf"\b(?:{kw})", pergunta, re.IGNORECASE | re.DOTALL):
            classes.update(lista)
    return classes

def _classes_por_intencao_ordenadas(pergunta: str) -> list:
    """Como _classes_por_intencao, mas em ordem de relevância: entradas do
    MAPA cujo trecho casado é mais longo (mais específico: "TPZMatCombinedSpacesT",
    "mixed Darcy") vêm antes das genéricas ("h(div)"); dentro de uma entrada
    vale a ordem da lista (a classe central primeiro)."""
    casadas = []
    for idx, (kw, lista) in enumerate(MAPA_INTENCAO_CLASSE.items()):
        m = re.search(rf"\b(?:{kw})", pergunta, re.IGNORECASE | re.DOTALL)
        if m:
            casadas.append((-len(m.group(0)), idx, lista))
    ordem = []
    for _, _, lista in sorted(casadas):
        for c in lista:
            if c not in ordem:
                ordem.append(c)
    return ordem


def _ordenar_classes_consulta(pergunta: str, classes_citadas: set) -> list:
    """Ordena classes para busca de headers/cards (as vagas são limitadas, então
    a ordem decide quem entra): classes da mensagem ATUAL em conversas
    multi-turno (última linha de `pergunta`) e `TPZVTKGeoMesh` quando a
    consulta combina malha geométrica + VTK; depois as classes citadas PELO
    NOME na pergunta; depois as sugeridas pela intenção, das mais
    específicas para as genéricas; o resto em ordem alfabética."""
    if not classes_citadas:
        return []
    prioritarias = set()
    if "\n" in pergunta:
        turno_atual = pergunta.rsplit("\n", 1)[-1]
        prioritarias = (find_tpz_classes_in_code(turno_atual) | _classes_por_intencao(turno_atual)) & classes_citadas
    if "TPZVTKGeoMesh" in classes_citadas:
        prioritarias.add("TPZVTKGeoMesh")
    # Garante determinismo total e coloca TPZVTKGeoMesh antes de TPZVTKGenerator quando aplicável
    ordem = sorted(prioritarias, key=lambda c: (0 if c == "TPZVTKGeoMesh" else 1, c))
    for c in sorted(find_tpz_classes_in_code(pergunta)) + _classes_por_intencao_ordenadas(pergunta):
        if c in classes_citadas and c not in ordem:
            ordem.append(c)
    ordem += sorted(classes_citadas - set(ordem))
    return ordem

def _expandir_consulta_dominio(pergunta: str) -> str:
    extras = [txt for padrao, txt in EXPANSAO_CONSULTA_DOMINIO.items()
              if re.search(padrao, pergunta, re.I) and txt not in pergunta]
    return f"{pergunta} ({'; '.join(extras)})" if extras else pergunta


def _recuperar_contexto(pergunta: str, headers_db, examples_db, wiki_db=None,
                        explicativa: bool = None, cortes: bool = True) -> tuple:
    """`cortes=False` desliga os cortes de score do rerank (só o K fica): os
    cortes estão calibrados para consultas em inglês e, com a pergunta em
    português, descartam quase tudo (ver pipeline/traducao.py)."""
    min_h, min_e, min_w = ((RERANK_MIN_HEADERS, RERANK_MIN_EXAMPLES, RERANK_MIN_WIKI)
                           if cortes else (None, None, None))
    pergunta = _expandir_consulta_dominio(pergunta)
    classes_citadas = find_tpz_classes_in_code(pergunta)
    classes_citadas |= _classes_por_intencao(pergunta)
    classes_ordenadas = _ordenar_classes_consulta(pergunta, classes_citadas)

    garantidos = _buscar_declaracoes_por_classe(headers_db, pergunta, classes_ordenadas, limite=K_HEADERS)

    pool_headers = max(K_HEADERS * EXAMPLE_POOL_MULT, K_HEADERS)
    h_pool = headers_db.max_marginal_relevance_search(
        pergunta, k=pool_headers, fetch_k=pool_headers * 2
    )
    h_candidates = _boost_por_classe(_despriorizar_legado(h_pool), classes_citadas, "classe")
    h_reranked = _rerank_docs(pergunta, h_candidates, K_HEADERS,
                              min_h, "headers")
    h_docs = _dedup_docs(garantidos + h_reranked)[:K_HEADERS]

    pool_examples = max(K_EXAMPLES * EXAMPLE_POOL_MULT, K_EXAMPLES)
    e_pool = examples_db.max_marginal_relevance_search(
        pergunta, k=pool_examples, fetch_k=pool_examples * 2
    )
    e_candidates = _boost_por_classe(_despriorizar_legado(e_pool), classes_citadas, "classes_usadas")
    e_docs = _rerank_docs(pergunta, e_candidates, K_EXAMPLES,
                          min_e, "exemplos")

    w_docs = []
    if wiki_db is not None:
        # Cards das classes citadas pelo nome são garantidos: entram no
        # início e não passam pela reserva de conceitos nem pelo corte de
        # score — fora isso perderiam o rerank para páginas de prosa
        cards_garantidos = _buscar_cards(wiki_db, classes_ordenadas)
        if explicativa is None:
            explicativa = _pergunta_e_explicativa(pergunta)
        w_pool = wiki_db.max_marginal_relevance_search(
            pergunta, k=K_WIKI * EXAMPLE_POOL_MULT, fetch_k=K_WIKI * EXAMPLE_POOL_MULT * 2
        )
        # Respostas aprovadas so entram pela busca propria (pergunta x pergunta)
        w_pool = [d for d in w_pool if d.metadata.get("tipo") != TIPO_MEMORIA]
        receita_explicativa = []
        if explicativa or _pede_snippet_curto(pergunta):
            # Pergunta teórica ou trecho curto não leva receita inteira... a
            # não ser que uma receita seja CLARAMENTE a fonte da resposta
            # (ex.: "o que é datavec?" → receita do material multifísico, que
            # é o único lugar que explica fVecShapeIndex). Só a melhor, e só
            # com rerank alto.
            receitas_pool = [d for d in w_pool if d.metadata.get("tipo") == "doc_fluxo"]
            w_pool = [d for d in w_pool if d.metadata.get("tipo") != "doc_fluxo"]
            if receitas_pool:
                melhor = _rerank_docs(pergunta, receitas_pool, 1, RECEITA_EXPLICATIVA_MIN, "receita")
                receita_explicativa = melhor[:1]
        w_boosted = _boost_por_classe(w_pool, classes_citadas, "classes_usadas")
        w_reranked = _rerank_docs(pergunta, w_boosted, K_WIKI * 3,
                                  min_w, "wiki") # Corte antes da reserva de conceitos
        w_docs = _reservar_vagas_conceitos(w_reranked, K_WIKI, K_WIKI_CONCEITOS)
        receita_classe = _receita_da_classe_rara(wiki_db, pergunta, find_tpz_classes_in_code(pergunta))
        memoria = buscar_memoria(wiki_db, pergunta) if memoria_ativa() else []
        w_docs = _dedup_docs(cards_garantidos + memoria + receita_classe + receita_explicativa + w_docs)

        # Classes cujo card verbatim já entrou em w_docs não precisam duplicar
        # o chunk bruto do .h em h_docs (economiza ~3-8 KB por consulta).
        classes_com_card = {
            Path(d.metadata.get("source", "")).stem
            for d in cards_garantidos
            if d.metadata.get("source")
        }
        if classes_com_card:
            h_docs = [
                d for d in h_docs
                if d.metadata.get("classe", "") not in classes_com_card
            ]

        receitas = [
            d for d in w_docs
            if d.metadata.get("tipo") == "doc_fluxo"
        ]
        if receitas:
            melhor_receita = max(
                receitas,
                key=lambda d: d.metadata.get("rerank_score", 0.0),
            )
            melhor_score = melhor_receita.metadata.get("rerank_score", 0.0)
            if melhor_score >= RERANK_STRONG_RECIPE:
                e_docs = e_docs[:1]
            # Remove receitas secundárias claramente mais fracas (evita colar
            # ~8 KB de outro problema quando a receita vencedora já disparou,
            # mantendo a 2ª receita quando há empate técnico como Poisson/H(div)).
            margem = 0.5 if melhor_score >= 5.0 else (1.5 if melhor_score >= 4.5 else None)
            if margem is not None:
                w_docs = [
                    d for d in w_docs
                    if d.metadata.get("tipo") != "doc_fluxo"
                    or d is melhor_receita
                    or (melhor_score - d.metadata.get("rerank_score", 0.0)) < margem
                ]

    all_docs = h_docs + e_docs + w_docs
    fontes = {doc.metadata.get("source", "?") for doc in all_docs}

    return h_docs, e_docs, w_docs, fontes
