import datetime
import json
import os
import queue
import re
import threading
import zlib
import time
from pathlib import Path

from .config import (
    NVIDIA_BASE_URL,
    NVIDIA_MODEL,
    GEMINI_MODEL,
    OLLAMA_MODEL,
    NUM_CTX,
    EMBED_MODEL,
    INDEX_DIR,
    WHITELIST_FILE,
    HEADERS_WHITELIST_FILE,
    METHODS_WHITELIST_FILE,
    CLASS_METHODS_INDEX_FILE,
    HEADER_INDEX_DIR,
    CLASS_HEADER_INDEX_FILE,
    COLLISIONS_FILE,
    LEGACY_CLASSES_FILE,
    LOG_INTERACOES_FILE,
    RENAMES_FILE,
    TEMPERATURE,
    MAX_RETRIES,
    THINKING_LIMITE_S,
    RETRY_PRECISO_LIMITE_S,
    NVIDIA_MODEL_PRECISO,
    MAX_TOKENS_RESPOSTA,
    K_HEADERS,
    K_EXAMPLES,
    EXAMPLE_POOL_MULT,
    COL_HEADERS,
    COL_EXAMPLES,
    COL_WIKI,
    K_WIKI,
    K_WIKI_CONCEITOS,
    INCLUDES_LIXO_CONHECIDOS,
    HEADERS_SISTEMA,
    NEOPZ_PREFIXES,
    NEOPZ_CXX,
    TIMEOUT_COMPILACAO,
    MAX_ERROS_RELATADOS,
    HYBRID_RECIPE_MIN_SCORE,
    ChatOllama,
    OllamaLLM,
    HuggingFaceEmbeddings,
    Chroma,
    ChatGoogleGenerativeAI,
    ChatOpenAI,
)

from .loader import (
    _carregar_whitelist,
    _carregar_headers_whitelist,
    _carregar_methods_whitelist,
    _carregar_class_methods_index,
    _carregar_enum_values_index,
    _carregar_class_header_index,
    _carregar_legacy_classes,
    _carregar_renames,
    _carregar_collisions,
    _carregar_system_prompt,
    _carregar_bancos,
)

from .consultas import (INSTRUCAO_FERRAMENTAS, consulta_ativa, criar_ferramentas,
                        gerar_com_consultas, max_chamadas)
from .retrieval import (
    _boost_por_classe,
    _DIRS_LEGADO,
    _DIRS_NAO_API,
    _fora_da_api,
    _despriorizar_legado,
    _pergunta_e_explicativa,
    _pede_snippet_curto,
    _reservar_vagas_conceitos,
    _dedup_docs,
    _buscar_declaracoes_por_classe,
    _buscar_declaracoes_por_nome,
    _buscar_cards,
    _recuperar_contexto,
)

from .validation import (
    _resposta_contem_codigo,
    _validar_codigo,
    _classe_negada_em_prosa,
    _somente_codigo,
    _extrair_includes,
    _includes_com_caminho,
    _validar_includes,
    _include_para_header,
    _motivo_indisponivel,
    _classes_indisponiveis,
    _validar_includes_por_classe,
    _validar_metodos,
    _classificar_classes_definidas,
    _validar_enums,
    _descrever_enum_invalido,
    _validar_namespaces,
)

from .correction import (
    _sugerir_correcoes,
    _whitelist_utilizavel,
    _corrigir_classes_automaticamente,
    _corrigir_metodos_automaticamente,
    _corrigir_includes_automaticamente,
    _incluir_header_gmsh,
    _corrigir_enums_automaticamente,
    _corrigir_namespaces_automaticamente,
    _corrigir_padroes_conhecidos,
)

from .compilation import (
    _extrair_blocos_codigo,
    cercar_codigo_solto,
    _montar_tu,
    _erro_denuncia_alucinacao,
    _neopz_prefix,
    _compilador_disponivel,
    _include_flags,
    _compilar_codigo,
    _classes_citadas_em_erros,
    _nomes_citados_em_erros,
)

from .prompt import (
    _montar_prompt,
    _formatar_contexto,
    _formatar_historico,
    _classes_do_contexto,
)

from .semantic_check import validar_semantica
from .execucao import (
    _descrever_falha_execucao,
    _executar_codigo,
    _execucao_falhou,
    _execucao_ligada,
    _instrucoes_cmake,
)

from . import (
    config,
    loader,
    retrieval,
    validation,
    correction,
    compilation,
    prompt,
    cpp_parser,
    llm_cache,
)

from .cpp_parser import (
    find_tpz_classes_in_code,
    find_suspicious_method_calls,
)

from .health_check import run_health_check
from .context import PipelineContext
from .limpeza import limpar_vazamentos, remover_duvidas_de_api
from .suposicoes import faltam_suposicoes
from .traducao import consulta_para_busca, parece_portugues
from .esqueleto import detectar_esqueleto, mensagem_retry as _mensagem_esqueleto


_MODELOS_LOCAIS = ("ChatOllama", "OllamaLLM", "Ollama")
_CHAT_MODELS = ("ChatOllama", "ChatGoogleGenerativeAI", "ChatOpenAI")


def _eh_modelo_local(llm) -> bool:
    return type(llm).__name__ in _MODELOS_LOCAIS


def _criar_llm_local():
    if ChatOllama is not None:
        return ChatOllama(model=OLLAMA_MODEL, temperature=TEMPERATURE, num_ctx=NUM_CTX, keep_alive=-1)
    if OllamaLLM is not None:
        return OllamaLLM(model=OLLAMA_MODEL, temperature=TEMPERATURE, num_ctx=NUM_CTX, keep_alive=-1)
    return None


def _payload_llm(llm, prompt_txt: str, system_base: str):
    if type(llm).__name__ in _CHAT_MODELS and system_base and prompt_txt.startswith(system_base):
        user_txt = prompt_txt[len(system_base):].lstrip("\n")
        return [("system", system_base), ("human", user_txt)]
    return prompt_txt


def _roteamento_hibrido_ativo() -> bool:
    return os.environ.get("ROTEAMENTO_HIBRIDO", "1") != "0"


def _escalonar_thinking_ativo() -> bool:
    return os.environ.get("ESCALONAR_THINKING", "1").strip().lower() not in ("0", "false", "no", "nao")


def _escalonar_agente_ativo() -> bool:
    return os.environ.get("ESCALONAR_AGENTE", "0").strip().lower() in ("1", "true", "yes", "sim")


def _desabilitar_fast_thinking(llm):
    """Devolve cópia de ChatOpenAI sem `enable_thinking=False` (ativa raciocínio profundo)."""
    if type(llm).__name__ != "ChatOpenAI" or not hasattr(llm, "model_copy"):
        return None
    extra = getattr(llm, "extra_body", None)
    if not isinstance(extra, dict):
        return None
    ctk = extra.get("chat_template_kwargs")
    if not isinstance(ctk, dict) or ctk.get("enable_thinking") is not False:
        return None
    novo_ctk = {k: v for k, v in ctk.items() if k != "enable_thinking"}
    novo_extra = {k: v for k, v in extra.items() if k != "chat_template_kwargs"}
    if novo_ctk:
        novo_extra["chat_template_kwargs"] = novo_ctk
    return llm.model_copy(update={"extra_body": novo_extra or None})


def _tem_receita_forte(w_docs: list, min_score: float = HYBRID_RECIPE_MIN_SCORE) -> bool:
    return any(
        d.metadata.get("tipo") == "doc_fluxo"
        and d.metadata.get("rerank_score", 0.0) >= min_score
        for d in (w_docs or [])
    )


def _retry_preciso_ativo() -> bool:
    return os.environ.get("RETRY_PRECISO", "0").strip().lower() in ("1", "true", "yes", "sim")


_LLM_PRECISO_RETRY = None


def _llm_preciso_para_retry(llm_principal):
    """Kimi para a 2a tentativa, quando o principal e o Fast da NVIDIA."""
    global _LLM_PRECISO_RETRY
    if type(llm_principal).__name__ != "ChatOpenAI" or not os.environ.get("NVIDIA_API_KEY"):
        return None
    if getattr(llm_principal, "model_name", "") == NVIDIA_MODEL_PRECISO:
        return None
    if _LLM_PRECISO_RETRY is None:
        _LLM_PRECISO_RETRY = obter_llm(NVIDIA_MODEL_PRECISO)
    return _LLM_PRECISO_RETRY


def _limite_escalonado(llm) -> float:
    if getattr(llm, "model_name", "") == NVIDIA_MODEL_PRECISO:
        return RETRY_PRECISO_LIMITE_S
    return THINKING_LIMITE_S


def _cards_das_classes_do_erro(wiki_db, classes: set, docs_presentes: list, limite: int = 3) -> list:
    """Cards existentes das classes citadas nos erros da tentativa anterior.

    A analise das falhas (ineditas2/reserva) mostrou que, no retry, o reforco
    trazia so o header cru da classe do erro mesmo quando havia um card com a
    nota certa (ex.: TPZGeoElSide, TPZGeoMeshTools, TPZCompMesh). Classes
    cujo card ja esta no contexto ficam de fora.
    """
    if wiki_db is None or not classes:
        return []
    presentes = {Path(d.metadata.get("source", "") or "").stem for d in docs_presentes
                 if d.metadata.get("tipo") == "doc_card"}
    return _buscar_cards(wiki_db, sorted(c for c in classes if c not in presentes), limite=limite)


def _selecionar_llm_tentativa(llm_principal, tentativa: int, explicativa: bool, w_docs: list):
    if (tentativa == 1
            and type(llm_principal).__name__ == "ChatGoogleGenerativeAI"
            and _roteamento_hibrido_ativo()
            and (explicativa or _tem_receita_forte(w_docs))):
        local = _criar_llm_local()
        if local is not None:
            print(f"  🔀 Roteamento híbrido: usando modelo local ({OLLAMA_MODEL}) na Tentativa 1 "
                  "(pergunta explicativa ou receita forte — poupando cota do Gemini)")
            return local, True
    if tentativa == 2 and _retry_preciso_ativo():
        preciso = _llm_preciso_para_retry(llm_principal)
        if preciso is not None:
            print(f"  🎯 Retry com o modelo preciso ({NVIDIA_MODEL_PRECISO}) na Tentativa 2")
            return preciso, False
    if tentativa >= 2 and _escalonar_thinking_ativo():
        escalonado = _desabilitar_fast_thinking(llm_principal)
        if escalonado is not None:
            print(f"  🧠 Escalonamento de retry: ativando raciocínio profundo (thinking=on) "
                  f"na Tentativa {tentativa}")
            return escalonado, False
    return llm_principal, False


def _com_rastro(resultado: dict, consultas: list, consulta: str, w_docs: list) -> dict:
    """Anota no resultado o que ajudou a montar a resposta (vai para o log e os evals)."""
    resultado["consultas"] = len(consultas)
    resultado["consultas_detalhe"] = list(consultas)
    resultado["consulta_busca"] = consulta
    resultado["memoria_usada"] = [Path(d.metadata.get("source", "")).stem for d in w_docs
                                  if d.metadata.get("tipo") == "doc_memoria"]
    return resultado


def _registrar_interacao(pergunta: str, resultado: dict, caminho: Path = LOG_INTERACOES_FILE):
    try:
        caminho.parent.mkdir(parents=True, exist_ok=True)
        registro = {
            "quando":                datetime.datetime.now().isoformat(timespec="seconds"),
            "pergunta":              pergunta,
            "consulta_busca":        resultado.get("consulta_busca", pergunta),
            "consultas_detalhe":     resultado.get("consultas_detalhe", []),
            "resposta":              resultado["resposta"],
            "valido":                resultado["valido"],
            "tentativas":            resultado["tentativas"],
            "correcoes_automaticas": resultado["correcoes_automaticas"],
            "alucinacoes":           resultado["alucinacoes"],
            "erros_semanticos":      resultado.get("erros_semanticos", []),
            "includes_errados":      sorted(resultado["includes"].keys()),
            "metodos_suspeitos":     [f"{c}::{m}" for c, m in resultado["metodos_suspeitos"]],
            "enums_invalidos":       sorted(resultado.get("enums_invalidos", {})),
            "compilacao":            resultado.get("compilacao", {}).get("status", "nao_executada"),
            "execucao":              resultado.get("execucao", {}).get("status", "nao_executada"),
            "erros_compilacao":      resultado.get("compilacao", {}).get("erros", []),
            "classes_legado":        resultado.get("classes_legado", []),
            "classes_indisponiveis": resultado.get("classes_indisponiveis", {}),
            "classes_usuario":       resultado.get("classes_usuario", {}),
            "fontes_nao_api":        resultado.get("fontes_nao_api", []),
            "fontes":                sorted(resultado["fontes"]),
        }
        with caminho.open("a", encoding="utf-8") as f:
            f.write(json.dumps(registro, ensure_ascii=False) + "\n")
    except Exception as e:
        print(f"  (log de interações falhou: {e})")


def _emitir(on_evento, tipo: str, texto: str):
    if on_evento is None:
        return
    try:
        on_evento(tipo, texto)
    except Exception:
        pass


def _recursos_validacao(ctx) -> dict:
    class_header_index = ctx.class_header_index or {}
    return dict(
        whitelist=ctx.whitelist,
        headers_whitelist=ctx.headers_whitelist,
        methods_whitelist=ctx.methods_whitelist or set(),
        class_header_index=class_header_index,
        class_methods_index=ctx.class_methods_index or {},
        collisions=ctx.collisions or {},
        renames=ctx.renames or {},
        legacy_classes=ctx.legacy_classes or set(),
        enum_values_index=getattr(ctx, "enum_values_index", None) or {},
        inheritance_index=getattr(ctx, "inheritance_index", None) or {},
        class_namespace_index=getattr(ctx, "class_namespace_index", None) or {},
        destinos=_whitelist_utilizavel(ctx.whitelist, class_header_index),
    )


def _verificar_resposta(
    resposta: str, *, whitelist, headers_whitelist, methods_whitelist,
    class_header_index, class_methods_index, collisions, renames,
    legacy_classes, destinos, enum_values_index=None, inheritance_index=None,
    class_namespace_index=None, pergunta=None, on_evento=None,
) -> dict:
    tem_codigo = _resposta_contem_codigo(resposta) and not _resposta_vazia(resposta)
    correcoes_automaticas = []

    # Classificação ANTES das correções: classes TPZ* definidas no corpo da
    # resposta — (A) redeclaração de classe real vira erro semântico,
    # (B) derivada de base real é "classe do usuário" (não é alucinação e
    # não pode ser auto-renomeada), (C) fachada continua alucinada.
    classes_usuario, classes_redeclaradas = ({}, [])
    if tem_codigo:
        classes_usuario, classes_redeclaradas = _classificar_classes_definidas(
            resposta, whitelist, pergunta)
        wl_metodos = set(whitelist or set()) | set(classes_usuario)
        metodos_wl = set(methods_whitelist or set()) | {
            m["name"] for info in classes_usuario.values() for m in info["metodos"]}
        cmi = dict(class_methods_index or {})
        for nome, info in classes_usuario.items():
            # Construtores de classes definidas pelo próprio usuário (ex.: com
            # lista de inicializadores `: TBase(id)` ou cópia implícita) são
            # validados pelo g++, não por heurística de aridade sobre o texto.
            cmi[nome] = {m["name"]: {"min_args": m["min_args"],
                                     "max_args": m["max_args"],
                                     "sigs": list(m.get("sigs", []))}
                         for m in info["metodos"] if m["name"] != nome}
        heranca_metodos = dict(inheritance_index or {})
        for nome, info in classes_usuario.items():
            heranca_metodos[nome] = info["bases"]
    else:
        wl_metodos = whitelist
        metodos_wl = methods_whitelist
        cmi = class_methods_index
        heranca_metodos = inheritance_index

    t0_val = time.monotonic()
    if tem_codigo:
        resposta, correcoes_padroes = _corrigir_padroes_conhecidos(resposta)
        correcoes_automaticas.extend(correcoes_padroes)

        resposta, correcoes_classes = _corrigir_classes_automaticamente(
            resposta, whitelist, renames, destinos=destinos,
            ignorar=set(classes_usuario))
        correcoes_automaticas.extend(correcoes_classes)

        resposta, correcoes_namespaces = _corrigir_namespaces_automaticamente(
            resposta, class_namespace_index)
        correcoes_automaticas.extend(correcoes_namespaces)

        resposta, correcoes_enums = _corrigir_enums_automaticamente(resposta, enum_values_index)
        correcoes_automaticas.extend(correcoes_enums)

        metodos_suspeitos_pre_correcao, _ = _validar_metodos(resposta, metodos_wl, wl_metodos, cmi, heranca_metodos)
        resposta, correcoes_metodos = _corrigir_metodos_automaticamente(
            resposta, metodos_suspeitos_pre_correcao, cmi, heranca_metodos,
        )
        correcoes_automaticas.extend(correcoes_metodos)

        resposta, correcoes_includes = _corrigir_includes_automaticamente(
            resposta, class_header_index, collisions, headers_whitelist,
        )
        correcoes_automaticas.extend(correcoes_includes)

        resposta, correcoes_gmsh = _incluir_header_gmsh(resposta)
        correcoes_automaticas.extend(correcoes_gmsh)

        if correcoes_automaticas:
            print(f"  🔧 Corrigido automaticamente: {', '.join(correcoes_automaticas)}")
            _emitir(on_evento, "status", f"🔧 Automatically fixed: {', '.join(correcoes_automaticas)}")

    classes_em_codigo = find_tpz_classes_in_code(_extrair_blocos_codigo(resposta))
    stems_headers = {Path(h).stem for h in (headers_whitelist or set()) if h.startswith("TPZ")}
    classes_alucinadas = [
        c for c in _validar_codigo(resposta, set(whitelist or set()) | set(classes_usuario))
        if not _classe_negada_em_prosa(c, resposta, pergunta)
        and not (c in stems_headers and c not in classes_em_codigo)
        and not (c not in classes_em_codigo and f'"{c}"' in resposta)
    ]
    if tem_codigo:
        includes_errados = _validar_includes(_somente_codigo(resposta), headers_whitelist)
        includes_por_classe = _validar_includes_por_classe(resposta, class_header_index, collisions)
        metodos_suspeitos, erros_aridade = _validar_metodos(resposta, metodos_wl, wl_metodos, cmi, heranca_metodos)
        erros_semanticos = validar_semantica(resposta, pergunta)
        erros_semanticos += [
            f"{nome} is a real NeoPZ class: do not redeclare it in your code; "
            f"#include its header and use it as is."
            for nome in classes_redeclaradas]
        esqueleto = detectar_esqueleto(resposta)
        if esqueleto:
            erros_semanticos.append(_mensagem_esqueleto(esqueleto))
        enums_invalidos = _validar_enums(resposta, enum_values_index)
        namespaces_faltando = _validar_namespaces(resposta, class_namespace_index)
    else:
        includes_errados = {}
        includes_por_classe = {}
        metodos_suspeitos = []
        erros_aridade = []
        erros_semanticos = []
        esqueleto = []
        enums_invalidos = {}
        namespaces_faltando = {}

    classes_legado_usadas = sorted(find_tpz_classes_in_code(_somente_codigo(resposta)) & legacy_classes)

    classes_indisponiveis = (_classes_indisponiveis(resposta, class_header_index)
                             if tem_codigo else {})

    nomes_ok = not (classes_alucinadas or includes_errados
                    or includes_por_classe or metodos_suspeitos
                    or erros_aridade or erros_semanticos or enums_invalidos
                    or namespaces_faltando)
    t_validacao = round(time.monotonic() - t0_val, 3)

    t0_comp = time.monotonic()
    compilacao = {"status": "nao_executada", "erros": [], "ignorados": 0}
    if nomes_ok and tem_codigo and classes_indisponiveis:
        fora = "; ".join(f"{c} ({m})" for c, m in sorted(classes_indisponiveis.items()))
        compilacao = {"status": "indisponivel", "erros": [], "ignorados": 0,
                      "motivo": f"code uses a class outside this installation: {fora}"}
        print(f"  ⚠️  Compilação pulada — {compilacao['motivo']}")
        _emitir(on_evento, "status", f"⚠️ Compilation skipped — {compilacao['motivo']}")
    elif nomes_ok and tem_codigo:
        _emitir(on_evento, "status", "🛠️ Compiling the generated code...")
        compilacao = _compilar_codigo(resposta)
        if compilacao["status"] == "erros":
            print(f"  ❌ O compilador recusou o código: {'; '.join(compilacao['erros'])}")
            _emitir(on_evento, "status",
                    "❌ The compiler rejected the code: " + "; ".join(compilacao["erros"]))
        elif compilacao["status"] == "inconclusivo":
            print(f"  ℹ️  Compilação inconclusiva — {compilacao['ignorados']} diagnóstico(s) "
                  "tratados como artefato do recorte, nenhum acusa API inexistente")
        elif compilacao["status"] == "timeout":
            print(f"  ⚠️  Compilação estourou {TIMEOUT_COMPILACAO}s — ignorada")
    t_compilacao = round(time.monotonic() - t0_comp, 3)

    t0_exec = time.monotonic()
    execucao = {"status": "nao_executada"}
    if compilacao["status"] == "ok" and _execucao_ligada():
        _emitir(on_evento, "status", "▶️ Running the generated program...")
        execucao = _executar_codigo(resposta)
        print(f"  ▶️  Execução: {execucao['status']}"
              + (f" — {execucao['erros'][0]}" if execucao.get("erros") else ""))
    t_execucao = round(time.monotonic() - t0_exec, 3)

    valido = (nomes_ok and compilacao["status"] != "erros"
              and not _execucao_falhou(execucao))
    if valido and compilacao["status"] == "ok":
        print("  ✅ Compilado — o g++ aceitou o código: classes, métodos e assinaturas "
              "existem de verdade (o resultado físico continua não verificado)")
    elif valido:
        print("  ✅ Nomes verificados — classes, headers e métodos existem no NeoPZ "
              "(semântica e assinaturas não são checadas)")

    if classes_alucinadas:
        print(f"  ⚠️  Classes não encontradas: {', '.join(classes_alucinadas)}")
    if includes_errados:
        print(f"  ⚠️  Headers não encontrados: {', '.join(includes_errados.keys())}")
    if includes_por_classe:
        print(f"  ⚠️  Header errado/faltando para classe: {includes_por_classe}")
    if metodos_suspeitos:
        print(f"  ⚠️  Métodos não encontrados: {metodos_suspeitos}")
    for erro in erros_aridade:
        print(f"  ⚠️  Erro de Aridade: {erro}")
    for erro in erros_semanticos:
        print(f"  ⚠️  Erro Semântico: {erro}")
    if enums_invalidos:
        print(f"  ⚠️  Valores de enum inexistentes: {', '.join(enums_invalidos)}")

    return {
        "resposta":              resposta,
        "tem_codigo":            tem_codigo,
        "nomes_ok":              nomes_ok,
        "valido":                valido,
        "alucinacoes":           classes_alucinadas or [],
        "erros_aridade":         erros_aridade or [],
        "erros_semanticos":      erros_semanticos or [],
        "esqueleto":             esqueleto,
        "includes":              includes_errados or {},
        "includes_por_classe":   includes_por_classe or {},
        "metodos_suspeitos":     metodos_suspeitos or [],
        "enums_invalidos":       enums_invalidos,
        "namespaces_faltando":   namespaces_faltando or {},
        "compilacao":            compilacao,
        "execucao":              execucao,
        "cmake":                 _instrucoes_cmake(resposta) if tem_codigo else "",
        "classes_legado":        classes_legado_usadas,
        "classes_indisponiveis": classes_indisponiveis,
        "classes_usuario":       {n: i["bases"] for n, i in classes_usuario.items()},
        "correcoes_automaticas": correcoes_automaticas,
        "tempos":                {"validacao_s": t_validacao,
                                  "compilacao_s": t_compilacao,
                                  "execucao_s": t_execucao},
    }


def _descrever_problemas(v: dict) -> list:
    problemas = []
    if v["alucinacoes"]:
        problemas.append("Classes that do not exist in NeoPZ: " + ", ".join(v["alucinacoes"]))
    for inc, sugestoes in v["includes"].items():
        dica = f" (did you mean: {', '.join(sugestoes)})" if sugestoes else ""
        problemas.append(f"Header that does not exist in NeoPZ: {inc}{dica}")
    for classe, inc in v["includes_por_classe"].items():
        problemas.append(f'Wrong or missing header for {classe}: use #include "{inc}"')
    if v["metodos_suspeitos"]:
        problemas.append("Methods not found in NeoPZ: " + ", ".join(
            f"{c}::{m}" for c, m in v["metodos_suspeitos"]))
    problemas.extend(f"Signature error (arity): {e}" for e in v["erros_aridade"])
    problemas.extend(f"Invalid enum value: {_descrever_enum_invalido(k, i)}"
                     for k, i in v["enums_invalidos"].items())
    problemas.extend(f"{c} lives in namespace {ns}: write {ns}::{c} "
                     f"or add 'using namespace {ns};'"
                     for c, ns in v.get("namespaces_faltando", {}).items())
    problemas.extend(f"Domain rule violated: {e}" for e in v["erros_semanticos"])
    problemas.extend(f"Compiler error: {e}" for e in v["compilacao"]["erros"])
    falha = _descrever_falha_execucao(v.get("execucao", {}))
    if falha:
        problemas.append(f"Runtime failure: {falha}")
    return problemas



def _resultado_de(v: dict, valido: bool, fontes, tentativas: int,
                  llm=None, diagnosticos: list = None) -> dict:
    return {
        "esqueleto": v.get("esqueleto", []),
        **{k: v[k] for k in ("alucinacoes", "erros_aridade", "erros_semanticos",
                             "includes", "includes_por_classe", "metodos_suspeitos",
                             "enums_invalidos", "namespaces_faltando", "compilacao", "execucao", "cmake", "classes_legado", "classes_indisponiveis",
                             "classes_usuario", "correcoes_automaticas")},
        "resposta":       limpar_vazamentos(v["resposta"]),
        "valido":         valido,
        "modelo":         (
            (getattr(llm, "model", None) or getattr(llm, "model_name", None) or type(llm).__name__)
            if llm is not None else "desconhecido"
        ),
        "diagnosticos":   diagnosticos if diagnosticos is not None else [],
        "fontes_nao_api": sorted(f for f in fontes if _fora_da_api(f) == "teste/benchmark"),
        "fontes":         set(fontes),
        "tentativas":     tentativas,
    }


_CERCA_ABRE_RE = re.compile(r"```[^\n]*")
MENSAGEM_VAZIA = ("The answer was empty. Write the complete answer: the direct answer "
                  "first and, if code was requested, the full code block.")
MENSAGEM_DEGENERADA = ("The previous answer got stuck repeating the same lines over and over. "
                       "Write the complete answer once, without repeating any line.")
_JANELA_REPETICAO = 6000
_RAZAO_REPETICAO = 0.10
RESPOSTA_VAZIA_FINAL = ("I could not produce an answer to this question after the automatic "
                        "retries. Please ask again, or split the question into smaller parts.")


_PRAZO_ESGOTADO = object()


def _com_prazo(fluxo, prazo: float):
    """Consome `fluxo` numa thread e devolve os pedaços até o instante
    `prazo` (time.monotonic). Passado o prazo, devolve _PRAZO_ESGOTADO e
    abandona a thread (daemon). Exceções do fluxo sobem aqui."""
    fila = queue.Queue()

    def consumir():
        try:
            for pedaco in fluxo:
                fila.put(("pedaco", pedaco))
            fila.put(("fim", None))
        except BaseException as e:  # noqa: BLE001 — repassada ao chamador
            fila.put(("erro", e))

    threading.Thread(target=consumir, daemon=True).start()
    while True:
        try:
            tipo, valor = fila.get(timeout=max(0.0, prazo - time.monotonic()))
        except queue.Empty:
            yield _PRAZO_ESGOTADO
            return
        if tipo == "fim":
            return
        if tipo == "erro":
            raise valor
        yield valor


def _eh_timeout(erro: Exception) -> bool:
    return ("timeout" in type(erro).__name__.lower()
            or "timed out" in str(erro).lower())


def _resposta_degenerada(texto) -> bool:
    """Saída presa num laço (rodada 8: a mesma linha de #include 3.700 vezes).
    Mede quanto os últimos 6 mil caracteres comprimem: texto repetido cai para
    ~0,01 da razão; a resposta normal mais repetitiva de todas as rodadas
    (material_multifisico, código com muitos blocos parecidos) fica em ~0,30."""
    if not texto or len(texto) < _JANELA_REPETICAO:
        return False
    trecho = texto[-_JANELA_REPETICAO:].encode("utf-8")
    return len(zlib.compress(trecho)) / len(trecho) < _RAZAO_REPETICAO


def _resposta_vazia(resposta) -> bool:
    """Vazia, só espaço ou só cercas de código sem conteúdo (rodada 7: 4
    respostas vazias passaram na validação e foram entregues)."""
    return not re.search(r"\w", _CERCA_ABRE_RE.sub("", resposta or ""))


def _pontuar_tentativa(v: dict) -> tuple:
    """Critério da melhor tentativa, em ordem: compilou e rodou (ou não havia
    o que rodar) > compilou mas falhou ao rodar > nomes válidos > o resto;
    no empate, menos problemas. Resposta vazia é sempre a pior. A compilação
    só roda com nomes válidos, então compilar já implica nomes ok."""
    if _resposta_vazia(v.get("resposta")):
        return (-1, 0)
    comp = (v.get("compilacao") or {}).get("status")
    if comp == "ok":
        nivel = 2 if _execucao_falhou(v.get("execucao") or {}) else 3
    else:
        nivel = 1 if v.get("nomes_ok") else 0
    return (nivel, -len(_descrever_problemas(v)))


_FALHAS_EXECUCAO_AVISO = {
    "crash": "crashed when it was run",
    "erro_execucao": "exited with an error when it was run",
    "timeout": "did not finish within the time limit when it was run",
    "erro_build": "compiled but failed to link",
    "resultado_inconsistente": "ran, but produced an inconsistent result",
}


def _anotar_falha_final(resultado: dict) -> dict:
    """Quando as tentativas acabam e o código ainda não compila (ou cai ao
    rodar), a resposta não pode parecer pronta: o usuário lê a prosa, não o
    status. Acrescenta UMA frase ao fim da resposta (rodada 5: 5 respostas
    quebradas entregues sem aviso). O detalhe do erro continua no rodapé."""
    if _resposta_vazia(resultado.get("resposta")):
        return dict(resultado, resposta=RESPOSTA_VAZIA_FINAL + "\n")
    compilacao = (resultado.get("compilacao") or {}).get("status")
    execucao = (resultado.get("execucao") or {}).get("status")
    nomes_invalidos = (list(resultado.get("alucinacoes") or [])
                       + [f"{c}::{m}" for c, m in resultado.get("metodos_suspeitos") or []]
                       + list(resultado.get("includes") or {})
                       + list(resultado.get("enums_invalidos") or {}))
    objeto = "code" if "```" in (resultado.get("resposta") or "") else "answer"
    if compilacao == "erros":
        motivo = "did not compile in the automatic check"
    elif execucao in _FALHAS_EXECUCAO_AVISO:
        motivo = _FALHAS_EXECUCAO_AVISO[execucao]
    elif resultado.get("esqueleto"):
        # Rodada 6: compila e roda, mas um passo ficou como placeholder
        # (chamada comentada, TODO, função que só devolve nullptr).
        motivo = "is incomplete: some steps are placeholders (" + "; ".join(resultado["esqueleto"][:2]) + ")"
    elif resultado.get("valido", True):
        resposta = resultado.get("resposta")
        limpa = remover_duvidas_de_api(resposta)
        return resultado if limpa == resposta else dict(resultado, resposta=limpa)
    # Rodada 7: a última tentativa falhou na checagem de nomes ou numa regra
    # de uso e nunca chegou a compilar — saía sem aviso nenhum.
    elif nomes_invalidos:
        motivo = "uses names that could not be found in NeoPZ (" + ", ".join(nomes_invalidos[:3]) + ")"
    elif resultado.get("erros_aridade"):
        motivo = "calls a NeoPZ method with the wrong number of arguments"
    elif resultado.get("erros_semanticos"):
        motivo = "breaks a NeoPZ usage rule flagged by the automatic check"
    elif resultado.get("includes_por_classe") or resultado.get("namespaces_faltando"):
        motivo = "has wrong headers or namespaces for some NeoPZ classes"
    else:
        return resultado
    aviso = (f"\n\n> ⚠️ **Warning:** this {objeto} {motivo}, and the automatic fixes did not "
             f"solve it. Treat it as a draft and check the errors reported below.")
    if aviso.strip() not in (resultado.get("resposta") or ""):
        resultado = dict(resultado, resposta=(resultado.get("resposta") or "").rstrip() + aviso + "\n")
    return resultado


def _anotar_suposicoes(pergunta: str, resultado: dict) -> dict:
    """Marca programa de simulacao sem a secao "Assumptions" quando a pergunta
    nao trouxe os dados fisicos. So registra (log + campo no resultado): a
    heuristica de "a pergunta trouxe valores" nao e firme o bastante para
    forcar uma nova tentativa."""
    resposta = (resultado or {}).get("resposta") or ""
    if resposta and faltam_suposicoes(pergunta, resposta):
        print("  ⚠️  Programa de simulação sem a seção 'Assumptions' (a pergunta não trouxe os dados físicos)")
        return dict(resultado, faltam_suposicoes=True)
    return resultado


def gerar_codigo(
    pergunta: str,
    ctx: PipelineContext = None,
    *,
    historico: list = None,
    on_evento=None,
    # ── Parâmetros legados (retrocompatibilidade com testes unitários) ──
    # Se `ctx` for passado, estes são IGNORADOS. Se `ctx` for None,
    # eles são usados para montar um contexto ad-hoc.
    llm=None, headers_db=None, examples_db=None,
    whitelist: set = None, headers_whitelist: set = None,
    system_base: str = None, class_header_index: dict = None,
    collisions: dict = None, wiki_db=None,
    methods_whitelist: set = None, class_methods_index: dict = None,
    renames: dict = None, legacy_classes: set = None,
    enum_values_index: dict = None, inheritance_index: dict = None,
    class_namespace_index: dict = None,
) -> dict:
    import difflib

    # ── Resolver contexto: PipelineContext ou kwargs legados ────────────
    if ctx is not None:
        llm                = ctx.llm
        headers_db         = ctx.headers_db
        examples_db        = ctx.examples_db
        wiki_db            = ctx.wiki_db
        whitelist          = ctx.whitelist
        headers_whitelist  = ctx.headers_whitelist
        methods_whitelist  = ctx.methods_whitelist
        class_header_index = ctx.class_header_index
        class_methods_index = ctx.class_methods_index
        collisions         = ctx.collisions
        renames            = ctx.renames
        legacy_classes     = ctx.legacy_classes
        enum_values_index  = ctx.enum_values_index
        inheritance_index  = ctx.inheritance_index
        class_namespace_index = ctx.class_namespace_index
        system_base        = ctx.system_base

    recursos = _recursos_validacao(PipelineContext(
        llm=llm, headers_db=headers_db, examples_db=examples_db, wiki_db=wiki_db,
        whitelist=whitelist, headers_whitelist=headers_whitelist,
        methods_whitelist=methods_whitelist, class_header_index=class_header_index,
        class_methods_index=class_methods_index, collisions=collisions,
        renames=renames, legacy_classes=legacy_classes, system_base=system_base,
        enum_values_index=enum_values_index or {},
        inheritance_index=inheritance_index or {},
        class_namespace_index=class_namespace_index or {},
    ))
    methods_whitelist = recursos["methods_whitelist"]
    renames = recursos["renames"]
    whitelist_destino = recursos["destinos"]

    classes_alucinadas = None
    includes_errados = None
    includes_por_classe = None
    metodos_suspeitos = None
    erros_aridade = None
    erros_compilacao = None
    erros_semanticos = None
    enums_invalidos = None
    erro_execucao = None

    melhor = None
    nota_melhor = None
    diagnosticos = []
    resposta_anterior = None

    consulta = pergunta
    if historico:
        perg_ant, resp_ant = historico[-1]
        classes_ant = sorted(find_tpz_classes_in_code(resp_ant or ""))[:6]
        sufixo_cls = f" ({' '.join(classes_ant)})" if classes_ant else ""
        consulta = f"{perg_ant}{sufixo_cls}\n{pergunta}"
    t0_rec = time.monotonic()
    eh_explicativa = _pergunta_e_explicativa(pergunta)
    llm_rapido = getattr(ctx, "llm_rapido", None) if ctx is not None else None
    consulta, traduzida = consulta_para_busca(consulta, llm_rapido or llm)
    h_docs, e_docs, w_docs, fontes = _recuperar_contexto(
        consulta, headers_db, examples_db, wiki_db,
        explicativa=eh_explicativa,
        cortes=traduzida or not parece_portugues(consulta),
    )
    t_recuperacao = round(time.monotonic() - t0_rec, 3)

    contexto = _formatar_contexto(h_docs, e_docs, w_docs)
    classes_contexto_fixo = _classes_do_contexto(h_docs, e_docs, w_docs)
    extras_acumulados = []
    consultas_feitas = []
    llm_principal = llm

    for tentativa in range(1, MAX_RETRIES + 2):
        print(f"  [Tentativa {tentativa}] Gerando resposta...")
        _emitir(on_evento, "tentativa", str(tentativa))

        llm, roteado_local = _selecionar_llm_tentativa(
            llm_principal, tentativa, eh_explicativa, w_docs
        )
        thinking_escalonado = (llm is not llm_principal and not roteado_local)
        if thinking_escalonado:
            _emitir(on_evento, "status", "🧠 Escalating retry to deep reasoning mode...")

        prompt_txt = _montar_prompt(
            pergunta, contexto, system_base, whitelist, headers_whitelist,
            classes_alucinadas, includes_errados, includes_por_classe,
            metodos_suspeitos, methods_whitelist,
            erros_aridade=erros_aridade,
            erros_compilacao=erros_compilacao,
            erros_semanticos=erros_semanticos,
            enums_invalidos=enums_invalidos,
            erro_execucao=erro_execucao,
            classes_contexto=classes_contexto_fixo,
            renames=renames,
            historico=historico,
            destinos=whitelist_destino,
            resposta_anterior=resposta_anterior,
            extras_docs=extras_acumulados or None,
        )

        tokens_estimados = len(prompt_txt) // 4
        if _eh_modelo_local(llm) and tokens_estimados > int(NUM_CTX * 0.9):
            print(f"  ⚠️  Prompt grande (~{tokens_estimados} tokens, NUM_CTX={NUM_CTX}) — risco de truncamento")

        t0_llm = time.monotonic()
        tempo_esgotado = False
        degenerada = False
        _MAX_RETRIES_API = 3
        llm_tentativa = llm
        fallback_local = False
        resposta = llm_cache.buscar(llm, prompt_txt)
        if resposta is not None:
            print("  💾 Resposta do LLM veio do cache")
            _emitir(on_evento, "token", resposta)
        if (resposta is None and consulta_ativa() and type(llm).__name__ == "ChatOpenAI"
                and not tempo_esgotado):
            try:
                resposta, feitas = gerar_com_consultas(
                    llm, _payload_llm(llm, prompt_txt + INSTRUCAO_FERRAMENTAS.format(max=max_chamadas()), system_base),
                    criar_ferramentas(recursos["class_methods_index"], recursos.get("inheritance_index") or {}, wiki_db),
                    max_chamadas(), _limite_escalonado(llm))
                consultas_feitas += [f"{n}({', '.join(str(v) for v in a.values())})" for n, a in feitas]
                _emitir(on_evento, "token", resposta)
            except Exception as e:
                print(f"  ⚠️  Consulta por ferramentas falhou ({type(e).__name__}: {e}) — gerando sem ferramentas.")
                resposta = None
        for _api_try in range(1, _MAX_RETRIES_API + 1):
            if resposta is not None:
                break
            payload = _payload_llm(llm, prompt_txt, system_base)
            try:
                pedacos = []
                # O relógio abaixo só confere quando chega um pedaço; com o
                # thinking calado a conexão fica parada (rodada 8: 2h25 em 23
                # perguntas). O timeout de rede cobre esse silêncio.
                limite_s = _limite_escalonado(llm)
                limite = ({"timeout": limite_s}
                          if thinking_escalonado and type(llm).__name__ == "ChatOpenAI" else {})
                fluxo = llm.stream(payload, **limite)
                gerado, proxima_checagem, cauda = 0, _JANELA_REPETICAO, ""
                if thinking_escalonado:
                    # Nem o relógio por pedaço nem o timeout de rede bastam: o
                    # servidor manda keep-alive sem conteúdo (rodada 8: 994 s
                    # numa tentativa "limitada" a 120 s). Prazo de parede.
                    fluxo = _com_prazo(fluxo, t0_llm + limite_s)
                for pedaco in fluxo:
                    if pedaco is _PRAZO_ESGOTADO:
                        tempo_esgotado = True
                        break
                    texto = pedaco.content if hasattr(pedaco, "content") else pedaco
                    if isinstance(texto, list):
                        texto = "".join(part.get("text", "") if isinstance(part, dict) else str(part) for part in texto)
                    texto = str(texto)
                    pedacos.append(texto)
                    _emitir(on_evento, "token", texto)
                    gerado += len(texto)
                    cauda = (cauda + texto)[-_JANELA_REPETICAO:]
                    if gerado >= proxima_checagem:
                        proxima_checagem = gerado + 2000
                        if _resposta_degenerada(cauda):
                            degenerada = True
                            break
                    if thinking_escalonado and time.monotonic() - t0_llm > limite_s:
                        tempo_esgotado = True
                        break
                resposta = "".join(pedacos)
                break
            except (AttributeError, NotImplementedError):
                ret = llm.invoke(payload)
                texto = ret.content if hasattr(ret, "content") else ret
                if isinstance(texto, list):
                    texto = "".join(part.get("text", "") if isinstance(part, dict) else str(part) for part in texto)
                resposta = str(texto)
                break
            except Exception as e:
                erro_str = str(e)
                if thinking_escalonado and _eh_timeout(e):
                    tempo_esgotado = True
                    resposta = ""
                    break
                if roteado_local and _api_try < _MAX_RETRIES_API:
                    print(f"  ⚠️  Ollama local indisponível no roteamento híbrido ({e}). Acionando Gemini...")
                    llm = llm_principal
                    roteado_local = False
                    continue
                if fallback_local and _api_try < _MAX_RETRIES_API:
                    print(f"  ⚠️  Ollama local indisponível no fallback ({e}). Retentando API remota após 3s...")
                    llm = llm_tentativa
                    fallback_local = False
                    time.sleep(3)
                    continue
                _erros_transientes = ("429", "502", "503", "504", "rate limit", "too many requests")
                if (not _eh_modelo_local(llm)
                        and any(tok in erro_str.lower() for tok in _erros_transientes)
                        and _api_try < _MAX_RETRIES_API):
                    print(f"  ⚠️  API remota indisponível ou limite atingido ({type(e).__name__}). "
                          f"Acionando o Ollama local ({OLLAMA_MODEL}) imediatamente...")
                    local = _criar_llm_local()
                    if local is not None:
                        llm = local
                        fallback_local = True
                        continue
                raise
        t_llm = round(time.monotonic() - t0_llm, 3)
        if degenerada or _resposta_degenerada(resposta):
            print(f"  ⚠️  Resposta degenerada (repetindo as mesmas linhas, {len(resposta or '')} caracteres) "
                  "— descartada, conta como falha.")
            degenerada, resposta = True, ""
        if tempo_esgotado:
            print(f"  ⏱️  Tentativa {tentativa} escalonada passou de {_limite_escalonado(llm):.0f}s "
                  "— abandonada; fica a melhor tentativa anterior.")
            diagnosticos.append({"tentativa": tentativa, "valido": False,
                                 "tempo_esgotado": True,
                                 "thinking_escalonado": thinking_escalonado,
                                 "tempos": {"llm_s": t_llm}})
            break
        if not _resposta_vazia(resposta):
            llm_cache.salvar(llm, prompt_txt, resposta)

        resposta = cercar_codigo_solto(resposta)
        v = _verificar_resposta(resposta, **recursos, pergunta=pergunta, on_evento=on_evento)
        if _resposta_vazia(v["resposta"]):
            if not degenerada:
                print("  ⚠️  Resposta vazia — conta como falha.")
            v = dict(v, nomes_ok=False, valido=False,
                     erros_semanticos=list(v["erros_semanticos"] or [])
                     + [MENSAGEM_DEGENERADA if degenerada else MENSAGEM_VAZIA])
        resposta = v["resposta"]
        resposta_anterior = resposta  # código pós-correção: o próximo retry deve EDITAR isto
        classes_alucinadas = v["alucinacoes"]
        includes_errados = v["includes"]
        includes_por_classe = v["includes_por_classe"]
        metodos_suspeitos = v["metodos_suspeitos"]
        erros_aridade = v["erros_aridade"] or None
        erros_semanticos = v["erros_semanticos"]
        enums_invalidos = v["enums_invalidos"]
        erros_compilacao = v["compilacao"]["erros"] or None
        erro_execucao = _descrever_falha_execucao(v["execucao"]) or None

        tempos_tentativa = dict(v.get("tempos", {}), llm_s=t_llm)
        if tentativa == 1:
            tempos_tentativa["recuperacao_s"] = t_recuperacao
        diagnosticos.append({
            "tentativa":           tentativa,
            "valido":              v["valido"],
            "alucinacoes":         sorted(v["alucinacoes"] or []),
            "includes_errados":    v["includes"] or [],
            "includes_por_classe": dict(v["includes_por_classe"] or {}),
            "metodos_suspeitos":   [list(m) for m in (v["metodos_suspeitos"] or [])],
            "erros_aridade":       v["erros_aridade"] or [],
            "erros_semanticos":    v["erros_semanticos"] or [],
            "enums_invalidos":     v["enums_invalidos"] or [],
            "namespaces_faltando": dict(v["namespaces_faltando"] or {}),
            "erros_compilacao":    (v["compilacao"]["erros"] or [])[:10],
            "erro_execucao":       erro_execucao,
            "thinking_escalonado": thinking_escalonado,
            "tempos":              tempos_tentativa,
        })

        if v["valido"]:
            return _anotar_suposicoes(pergunta, _com_rastro(
                _resultado_de(v, True, fontes, tentativa, llm, diagnosticos), consultas_feitas, consulta, w_docs))

        pontos = _pontuar_tentativa(v)
        if melhor is None or pontos > nota_melhor:
            melhor, nota_melhor = _resultado_de(v, False, fontes, tentativa, llm, diagnosticos), pontos

        _CAMPOS_DIAGNOSTICO = ("alucinacoes", "includes_errados", "includes_por_classe",
                               "metodos_suspeitos", "erros_aridade", "erros_semanticos",
                               "enums_invalidos", "namespaces_faltando",
                               "erros_compilacao", "erro_execucao")
        if (tentativa > 1
                and all(diagnosticos[-1][c] == diagnosticos[-2][c]
                        for c in _CAMPOS_DIAGNOSTICO)):
            print("  ⚠️  Diagnóstico idêntico ao anterior — abortando retry.")
            break

        if tentativa >= MAX_RETRIES + 1:
            print("  ⚠️  Limite de tentativas atingido.")
            break

        if not _eh_modelo_local(llm):
            print("  ⏳ Aguardando 3s antes de tentar novamente para poupar a API...")
            time.sleep(3)

        docs_atuais = h_docs + extras_acumulados
        classes_reforco = set()
        docs_semanticos = []
        for c in classes_alucinadas or []:
            if c in renames and renames[c] in whitelist_destino:
                classes_reforco.add(renames[c])
            classes_reforco.update(
                difflib.get_close_matches(c, whitelist_destino, n=2, cutoff=0.6))
            try:
                docs_semanticos.extend(headers_db.similarity_search(f"{c} {pergunta}", k=2))
            except Exception:
                pass
        for cls, _metodo in metodos_suspeitos or []:
            classes_reforco.add(cls)
        classes_reforco |= _classes_citadas_em_erros(erros_compilacao or [], whitelist)
        classes_reforco |= _classes_citadas_em_erros(erros_aridade or [], whitelist)
        cards_erro = _cards_das_classes_do_erro(wiki_db, classes_reforco, w_docs + extras_acumulados)
        classes_com_card_erro = {Path(d.metadata.get("source", "")).stem for d in cards_erro}
        classes_reforco -= {d.metadata.get("classe", "") for d in docs_atuais}
        # O card ja traz as declaracoes publicas verbatim + as notas: o header
        # cru da mesma classe so duplicaria (e e o que o modelo ja errou)
        classes_reforco -= classes_com_card_erro

        extras = _buscar_declaracoes_por_classe(headers_db, pergunta, classes_reforco, limite=K_HEADERS)
        extras += _buscar_declaracoes_por_nome(
            headers_db, _nomes_citados_em_erros(erros_compilacao or []), limite=2)
        extras = cards_erro + _despriorizar_legado(_dedup_docs(extras + docs_semanticos))
        ja_presentes = {d.page_content for d in docs_atuais}
        extras = [d for d in extras if d.page_content not in ja_presentes]
        if extras:
            extras_acumulados = _dedup_docs(extras_acumulados + extras)
            fontes |= {d.metadata.get("source", "?") for d in extras}
            nomes = ", ".join(sorted(
                {d.metadata.get("classe") or Path(d.metadata.get("source", "?")).name for d in extras}
            ))
            print(f"  📚 Contexto reforçado com declarações de: {nomes}")

        motivo = ("Compilation failed" if erros_compilacao
                  else "The program failed at runtime" if erro_execucao
                  else "Validation problems detected")
        _emitir(on_evento, "status", f"↩️ {motivo} — fixing and generating again...")
        print("  ↩️  Corrigindo na próxima tentativa...")

    melhor_resultado = melhor
    if melhor["tentativas"] != tentativa:
        print(f"  ↩️  Devolvendo a melhor tentativa, a {melhor['tentativas']} (critério: "
              "rodou > compilou > nomes válidos > menos problemas).")
    melhor["tentativa_escolhida"] = melhor["tentativas"]
    melhor["tentativas"] = tentativa
    _com_rastro(melhor, consultas_feitas, consulta, w_docs)

    if (_escalonar_agente_ativo()
            and ctx is not None
            and not eh_explicativa
            and not _eh_modelo_local(llm_principal)
            and not getattr(ctx, "_em_escalonamento_agente", False)):
        print("  🤖 Escalonamento final: acionando o modo Agente após esgotar retries do RAG...")
        _emitir(on_evento, "status", "🤖 Escalating to Agent mode after RAG retries failed...")
        from .agent import gerar_codigo_agente
        ctx._em_escalonamento_agente = True
        try:
            res_agente = gerar_codigo_agente(
                pergunta, ctx, historico=historico, on_evento=on_evento
            )
        except Exception as e:
            print(f"  ⚠️  Escalonamento para o Agente falhou ({type(e).__name__}: {e}) — "
                  "mantendo melhor tentativa do RAG.")
            res_agente = None
        finally:
            ctx._em_escalonamento_agente = False
        if res_agente and (
            res_agente.get("valido")
            or (
                res_agente.get("compilacao", {}).get("status") == "ok"
                and melhor_resultado.get("compilacao", {}).get("status") != "ok"
            )
        ):
            res_agente["tentativas"] = tentativa + res_agente.get("tentativas", 1)
            res_agente["diagnosticos"] = diagnosticos + res_agente.get("diagnosticos", [])
            return _anotar_suposicoes(pergunta, _anotar_falha_final(res_agente))

    return _anotar_suposicoes(pergunta, _anotar_falha_final(melhor_resultado))


def obter_llm(modelo: str | None = None):
    """LLM do provedor configurado. `modelo` troca só o modelo da NVIDIA (opção do app)."""
    llm_cache.ativar_se_configurado()
    usar_local = os.environ.get("USAR_LOCAL", "").strip().lower() in ("1", "true", "yes", "sim")
    if not usar_local:
        if os.environ.get("LLM_API_KEY") and ChatOpenAI is not None:
            modelo = os.environ.get("LLM_MODEL") or NVIDIA_MODEL
            base_url = os.environ.get("LLM_BASE_URL") or None
            print(f"  ☁️  Usando API compatível com OpenAI ({modelo})...")
            kwargs = dict(
                model=modelo,
                api_key=os.environ["LLM_API_KEY"],
                temperature=TEMPERATURE,
                max_retries=0,
                max_tokens=MAX_TOKENS_RESPOSTA,
            )
            if base_url:
                kwargs["base_url"] = base_url
            return ChatOpenAI(**kwargs)
        if os.environ.get("NVIDIA_API_KEY") and ChatOpenAI is not None:
            modelo = modelo or os.environ.get("NVIDIA_MODEL") or NVIDIA_MODEL
            base_url = os.environ.get("NVIDIA_BASE_URL") or NVIDIA_BASE_URL
            thinking = os.environ.get("NVIDIA_THINKING", "0").strip().lower() in ("1", "true", "yes", "sim")
            kwargs = dict(
                model=modelo,
                api_key=os.environ["NVIDIA_API_KEY"],
                base_url=base_url,
                temperature=TEMPERATURE,
                max_retries=0,
                max_tokens=MAX_TOKENS_RESPOSTA,
            )
            if not thinking and modelo.startswith(("nvidia/nemotron", "minimaxai/", "z-ai/")):
                kwargs["extra_body"] = {"chat_template_kwargs": {"enable_thinking": False}}
            modo_think = "thinking=on" if thinking else "fast"
            print(f"  ☁️  Usando NVIDIA NIM ({modelo}, {modo_think}) via API...")
            return ChatOpenAI(**kwargs)
        if os.environ.get("GOOGLE_API_KEY") and ChatGoogleGenerativeAI is not None:
            modelo = os.environ.get("GEMINI_MODEL") or GEMINI_MODEL
            print(f"  ☁️  Usando Gemini ({modelo}) via API...")
            return ChatGoogleGenerativeAI(model=modelo, temperature=TEMPERATURE, max_retries=0)
    local = _criar_llm_local()
    if local is None:
        print("Erro: Nenhum provedor de LLM (NVIDIA/OpenAI, Gemini ou Ollama) foi encontrado.")
        exit(1)
    print(f"  💻 Usando modelo local ({OLLAMA_MODEL}) via Ollama ({type(local).__name__})...")
    return local


def modelo_preciso_disponivel() -> bool:
    """A opção de modelo só existe com a chave da NVIDIA (o id do modelo é do catálogo dela)."""
    usar_local = os.environ.get("USAR_LOCAL", "").strip().lower() in ("1", "true", "yes", "sim")
    return (not usar_local and bool(os.environ.get("NVIDIA_API_KEY"))
            and not os.environ.get("LLM_API_KEY") and ChatOpenAI is not None)


def main():
    ctx = PipelineContext.load()

    print("\n" + "=" * 50)
    print("  🤖 LabMeC Assistant Ready!")
    print("  Type 'exit' to quit.")
    print("=" * 50 + "\n")

    historico = []

    while True:
        pergunta = input("You: ").strip()

        if pergunta.lower() in ("exit", "quit", "sair"):
            print("Exiting. Good work!")
            break

        if not pergunta:
            continue

        print("\n[Thinking: searching documentation and generating an answer...]")

        resultado = gerar_codigo(pergunta, ctx, historico=historico)

        historico.append((pergunta, resultado["resposta"]))
        del historico[:-6]

        print("\nLabMeC Assistant:\n")
        print(resultado["resposta"])
        print()

        if resultado["correcoes_automaticas"]:
            print(f"🔧 Automatic fixes (classes/methods/headers): {', '.join(resultado['correcoes_automaticas'])}")
        if resultado["alucinacoes"]:
            print(f"⚠️  Unverified classes: {', '.join(resultado['alucinacoes'])}")
        if resultado["includes"]:
            print(f"⚠️  Unverified headers: {', '.join(resultado['includes'].keys())}")
        if resultado["includes_por_classe"]:
            faltando_fmt = ", ".join(f"{c} → {h}" for c, h in resultado["includes_por_classe"].items())
            print(f"⚠️  Wrong/missing header for class (deterministic index): {faltando_fmt}")
        if resultado["metodos_suspeitos"]:
            metodos_fmt = ", ".join(f"{c}::{m}" for c, m in resultado["metodos_suspeitos"])
            print(f"⚠️  Methods not found in NeoPZ (global whitelist): {metodos_fmt}")
        if resultado.get("enums_invalidos"):
            print("⚠️  Invalid enum values:")
            for chave, info in resultado["enums_invalidos"].items():
                print(f"   - {_descrever_enum_invalido(chave, info)}")
        if resultado.get("erros_semanticos"):
            print("⚠️  Semantic errors (domain rules violated):")
            for erro in resultado["erros_semanticos"]:
                print(f"   - {erro}")
        if resultado["compilacao"]["erros"]:
            print("❌ The compiler rejected the code (an error the name check does not catch):")
            for e in resultado["compilacao"]["erros"]:
                print(f"   - {e}")
        if resultado["classes_legado"]:
            dicas = [
                f"{c} → prefer {ctx.renames[c]}" if c in ctx.renames else c
                for c in resultado["classes_legado"]
            ]
            print(f"⚠️  Old API ({'/'.join(_DIRS_LEGADO)}) used: {', '.join(dicas)}")
            print("   These classes exist, but they are legacy — prefer the current NeoPZ API")
        if resultado.get("classes_indisponiveis"):
            indisp_fmt = ", ".join(f"{c} ({m})"
                                   for c, m in sorted(resultado["classes_indisponiveis"].items()))
            print(f"⚠️  Class exists in NeoPZ but is not available here: {indisp_fmt}")
            print("   The code will not compile without that header — compilation was skipped,")
            print("   this is not a model hallucination (see _classes_indisponiveis)")
        if resultado.get("classes_usuario"):
            fmt = ", ".join(f"{n} (derived from {', '.join(b)})"
                            for n, b in resultado["classes_usuario"].items())
            print(f"ℹ️  Classes defined in the answer (not part of NeoPZ): {fmt}")
        if resultado.get("fontes_nao_api"):
            nomes = ", ".join(Path(f).name for f in resultado["fontes_nao_api"])
            print(f"ℹ️  Test/benchmark sources consulted: {nomes}")
            print(f"   ({'/'.join(_DIRS_NAO_API)} become separate executables, not part of libpz —")
            print("    useful to understand the class, not as a canonical usage example)")
        execucao = resultado.get("execucao", {}).get("status", "nao_executada")
        if execucao not in ("nao_executada", "nao_aplicavel"):
            print(f"▶️  Execution: {execucao}")
            if resultado["execucao"].get("saida"):
                print("   " + resultado["execucao"]["saida"].replace("\n", "\n   "))
        if resultado["valido"] and resultado.get("cmake"):
            print("\n" + resultado["cmake"] + "\n")
        if resultado["valido"] and resultado["compilacao"]["status"] == "ok":
            print("✅ Compiled: g++ accepted the code — classes, methods and signatures really exist")
            print("   (compiling does NOT verify the physical result — check that the material/formulation fits the problem)")
        elif resultado["valido"]:
            print("✅ Names verified: classes, headers and methods exist in NeoPZ")
            print("   (semantics and signatures are NOT checked — check that the material/method fits the problem)")

        fontes_curtas = [Path(f).name for f in resultado["fontes"]]
        print(f"📄 Sources ({resultado['tentativas']} attempt(s)): {', '.join(fontes_curtas)}")
        print("-" * 50 + "\n")

        _registrar_interacao(pergunta, resultado)


if __name__ == "__main__":
    main()
