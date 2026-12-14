import difflib
import re
from pathlib import Path

from .config import INCLUDES_LIXO_CONHECIDOS
from .correction import _sugerir_correcoes
from .cpp_parser import find_tpz_classes_in_code
from .suposicoes import instrucao_para
from .validation import _descrever_enum_invalido


def _formatar_contexto(h_docs: list, e_docs: list, w_docs: list = None) -> str:
    partes = []

    if h_docs:
        partes.append("=== CLASS DECLARATIONS (real NeoPZ interface) ===")
        for doc in h_docs:
            classe = doc.metadata.get("classe", "")
            label = f"[Class: {classe}]" if classe else "[Header]"
            partes.append(f"{label}\n{doc.page_content}")
        partes.append("=== END OF DECLARATIONS ===")

    if e_docs:
        partes.append("\n=== USAGE EXAMPLES ===")
        for doc in e_docs:
            fonte = Path(doc.metadata.get("source", "")).name
            partes.append(f"[File: {fonte}]\n{doc.page_content}")
        partes.append("=== END OF EXAMPLES ===")

    if w_docs:
        partes.append("\n=== VERIFIED DOCUMENTATION (analysis wiki) ===")
        for doc in w_docs:
            titulo = doc.metadata.get("titulo", Path(doc.metadata.get("source", "")).stem)
            tipo   = doc.metadata.get("tipo", "")
            label  = f"[{titulo} | {tipo}]" if tipo else f"[{titulo}]"
            if tipo == "doc_memoria":
                label = ("[Approved answer to a similar question (compiled and ran; a person "
                         "reviewed it). Reuse what applies, adapt the rest to this question]")
            partes.append(f"{label}\n{doc.page_content}")
        partes.append("=== END OF DOCUMENTATION ===")

    return "\n\n---\n\n".join(partes)


def _formatar_historico(historico: list, max_trocas: int = 3, max_chars_resposta: int = 4500) -> str:
    if not historico:
        return ""
    partes = []
    for pergunta_ant, resposta_ant in historico[-max_trocas:]:
        resposta_ant = resposta_ant or ""
        if len(resposta_ant) > max_chars_resposta:
            resposta_ant = resposta_ant[:max_chars_resposta] + "\n[... answer truncated ...]"
        partes.append(f"Student: {pergunta_ant}\nAssistant: {resposta_ant}")
    return (
        "\n\nCONVERSATION HISTORY (context only — the current task is at the end):\n"
        + "\n---\n".join(partes)
        + "\n(NOTE: If the current task asks to modify, extend, or add features to a complete program "
        "from the history above, output the COMPLETE updated C++ program — including main() and all "
        "helper functions — inside ONE single ```cpp block. Do NOT split the answer into the previous "
        "program plus a separate add-on snippet block.)"
    )


def _classes_do_contexto(h_docs: list, e_docs: list, w_docs: list = None) -> set:
    classes = set()
    for doc in h_docs or []:
        c = doc.metadata.get("classe", "") or ""
        if c:
            classes.add(c)
    for doc in (e_docs or []) + (w_docs or []):
        valor = doc.metadata.get("classes_usadas", "") or ""
        classes.update(x.strip() for x in valor.split(",") if x.strip())
    return classes


def _montar_prompt(
    pergunta: str,
    contexto: str,
    system_base: str,
    whitelist: set,
    headers_whitelist: set,
    classes_alucinadas: list = None,
    includes_errados: dict = None,
    includes_por_classe: dict = None,
    metodos_suspeitos: list = None,
    methods_whitelist: set = None,
    erros_aridade: list = None,
    erros_compilacao: list = None,
    erros_semanticos: list = None,
    enums_invalidos: dict = None,
    erro_execucao: str = None,
    classes_contexto: set = None,
    renames: dict = None,
    historico: list = None,
    destinos: set = None,
    resposta_anterior: str = None,
    extras_docs: list = None,
) -> str:
    destinos = whitelist if destinos is None else destinos

    referencia = classes_contexto or destinos
    classes_reais = ", ".join(sorted(referencia)[:40]) if referencia else "—"

    instrucao_correcao = ""

    if classes_alucinadas:
        renames = renames or {}
        sugestoes = _sugerir_correcoes(classes_alucinadas, destinos)
        linhas = []
        for classe, matches in sugestoes.items():
            if classe in renames and renames[classe] in destinos:
                linhas.append(
                    f"  - '{classe}' was RENAMED in the current NeoPZ. Use '{renames[classe]}' instead."
                )
            elif matches:
                linhas.append(f"  - '{classe}' does not exist. Did you mean: {', '.join(matches)}?")
            else:
                linhas.append(f"  - '{classe}' does not exist and there is no similar class.")
        instrucao_correcao += (
            "\n\n⚠️ INVALID CLASSES:\n"
            + "\n".join(linhas)
        )

    if includes_errados:
        linhas_inc = []
        for inc, sugs in includes_errados.items():
            if sugs:
                linhas_inc.append(f"  - '#include \"{inc}\"' does NOT exist. Use instead: {', '.join(sugs)}")
            else:
                linhas_inc.append(
                    f"  - '#include \"{inc}\"' does NOT exist and there is NO similar header. "
                    f"There is NO single header in NeoPZ. Include the specific header "
                    f"of each class used (e.g. \"pzgmesh.h\" for TPZGeoMesh, "
                    f"\"pzcmesh.h\" for TPZCompMesh)."
                )
        instrucao_correcao += (
            "\n\n⚠️ FIX THE HEADERS — MANDATORY:\n"
            + "\n".join(linhas_inc)
            + "\nDO NOT repeat the invalid header in the next answer."
        )

    if includes_por_classe:
        linhas_idx = [
            f"  - You used '{classe}' but did not include \"{header}\". Add: #include \"{header}\""
            for classe, header in includes_por_classe.items()
        ]
        instrucao_correcao += (
            "\n\n⚠️ MISSING HEADERS (according to the class→header index, source of truth):\n"
            + "\n".join(linhas_idx)
        )

    if metodos_suspeitos:
        linhas_met = []
        for classe, metodo in metodos_suspeitos:
            sugestoes = difflib.get_close_matches(metodo, methods_whitelist or set(), n=3, cutoff=0.6)
            if methods_whitelist and metodo in methods_whitelist:
                # existe no NeoPZ, mas em OUTRA classe — não nessa nem nas bases dela
                linhas_met.append(
                    f"  - '{classe}::{metodo}' does NOT exist on class {classe} (nor its bases). "
                    f"'{metodo}' belongs to a different class — check the class declarations of the context."
                )
            elif sugestoes:
                linhas_met.append(
                    f"  - '{classe}::{metodo}' does NOT exist in NeoPZ. Did you mean: {', '.join(sugestoes)}?"
                )
            else:
                linhas_met.append(
                    f"  - '{classe}::{metodo}' does NOT exist in NeoPZ and there is no similar method. "
                    f"Use a real method of {classe} (or of its bases) that does the job."
                )
        instrucao_correcao += (
            "\n\n⚠️ INVENTED METHODS:\n"
            + "\n".join(linhas_met)
            + "\nDO NOT use a method just because it seems logical — check the class declarations in the context."
        )

    if erros_aridade:
        dica_vec = ""
        if any("TPZManVector::TPZManVector" in e or "TPZVec::TPZVec" in e for e in erros_aridade):
            dica_vec = (
                "\n  - To initialize a TPZManVector or TPZVec with element values, "
                "use a brace-enclosed initializer list: `TPZManVector<REAL, 3> v = {x, y, z};` "
                "(NEVER parentheses `v(x, y, z)`)."
            )
        instrucao_correcao += (
            "\n\n⚠️ ARITY ERROR (WRONG NUMBER OF ARGUMENTS):\n"
            + "\n".join(f"  - {e}" for e in erros_aridade)
            + dica_vec
            + "\nCheck the correct method signature in the provided class declarations."
        )

    if enums_invalidos:
        instrucao_correcao += (
            "\n\n⚠️ INVALID ENUM VALUES:\n"
            + "\n".join(f"  - {_descrever_enum_invalido(k, i)}" for k, i in enums_invalidos.items())
            + "\nUse ONLY one of the valid values listed above, choosing by its description."
        )

    if erros_compilacao:
        instrucao_correcao += (
            "\n\n❌ THE COMPILER (g++) REJECTED THE PREVIOUS CODE:\n"
            + "\n".join(f"  - {e}" for e in erros_compilacao)
            + "\nEach line above is an API that does NOT exist the way you wrote it.\n"
            "Pay attention to 'has no member named X in Y' / 'no member named X': method X\n"
            "does NOT belong to class Y — even if it exists in ANOTHER NeoPZ class.\n"
            "Use only the methods that appear in the declaration of the class itself,\n"
            "in the context above. Do not swap the method for a 'similar' one without checking."
        )

    if erro_execucao:
        instrucao_correcao += (
            "\n\n❌ THE PREVIOUS CODE COMPILED BUT FAILED AT RUNTIME:\n"
            + "\n".join(f"  {l}" for l in erro_execucao.splitlines())
            + "\nFind the cause in the code (wrong setup order, missing call, wrong sizes or ids)\n"
            "and fix it. If NeoPZ stopped at a check (DebugStop), the excerpt above shows the\n"
            "condition that failed."
        )

    if erros_semanticos:
        instrucao_correcao += (
            "\n\n⚠️ SEMANTIC ERROR (NEOPZ RULES VIOLATED):\n"
            + "\n".join(f"  - {e}" for e in erros_semanticos)
            + "\nThe previous code has modeling or physics errors that the compiler did not catch.\n"
            "Follow the instructions above strictly in the next answer."
        )

    if resposta_anterior and instrucao_correcao:
        instrucao_correcao += (
            "\n\nYOUR PREVIOUS CODE (rejected — fix ONLY the flagged parts, keep the rest):\n"
            + resposta_anterior
        )
        instrucao_correcao += (
            "\nEdit the code above: fix the flagged parts and keep everything else unchanged."
            "\nWrite the answer for the USER as if it were your first one: the user never saw"
            " the previous code nor this review, so do NOT mention flagged issues, fixes,"
            " corrections, the previous version or 'the context'."
        )
    elif instrucao_correcao:
        instrucao_correcao += "\nRewrite the code using the correct names."

    bloco_extra = ""
    if extras_docs:
        partes_extra = ["\n\n=== ADDITIONAL DECLARATIONS (for retry) ==="]
        for doc in extras_docs:
            classe = doc.metadata.get("classe", "")
            if doc.metadata.get("tipo") == "doc_card":
                label = f"[API card: {Path(doc.metadata.get('source', '')).stem}]"
            else:
                label = f"[Class: {classe}]" if classe else "[Header]"
            partes_extra.append(f"{label}\n{doc.page_content}")
        partes_extra.append("=== END OF ADDITIONAL DECLARATIONS ===")
        bloco_extra = "\n\n---\n\n".join(partes_extra)

    aviso_pergunta = ""
    universo_classes = (whitelist or set()) | (destinos or set())
    if pergunta and universo_classes:
        inexistentes_pergunta = sorted(
            c for c in find_tpz_classes_in_code(pergunta)
            if c not in universo_classes and c not in (renames or {})
        )
        if inexistentes_pergunta:
            lista_inex = ", ".join(inexistentes_pergunta)
            aviso_pergunta = (
                f"\n\n⚠️ NON-EXISTENT CLASSES MENTIONED IN THE QUESTION:\n"
                f"  - The class(es) {lista_inex} mentioned in the user's question DO NOT EXIST in NeoPZ.\n"
                f"  - Do NOT write code using {lista_inex} and do NOT invent headers for them.\n"
                f"  - Explain clearly that {lista_inex} does not exist in NeoPZ and suggest/use real NeoPZ classes from the context."
            )
    if pergunta:
        headers_lixo_pergunta = sorted({
            m.group(0) for m in re.finditer(
                r"\b(?:" + "|".join(re.escape(h) for h in INCLUDES_LIXO_CONHECIDOS) + r")\b",
                pergunta, re.IGNORECASE,
            )
        })
        if headers_lixo_pergunta:
            lista_hdr = ", ".join(f'"{h}"' for h in headers_lixo_pergunta)
            aviso_pergunta += (
                f"\n\n⚠️ NON-EXISTENT UMBRELLA HEADER MENTIONED IN THE QUESTION:\n"
                f"  - The header(s) {lista_hdr} DO NOT EXIST in NeoPZ — there is NO single umbrella header.\n"
                f"  - MANDATORY FIRST SENTENCE: Begin your prose answer by explicitly stating that {lista_hdr} does NOT exist in NeoPZ and that there is no single umbrella header, then show the specific per-class headers instead."
            )

    lembrete_multiturno = ""
    if historico:
        lembrete_multiturno = (
            "\nMULTI-TURN OUTPUT RULE: If this task modifies, extends, or adds features to a "
            "complete program from the conversation history, update main() and any helper function "
            "signatures directly inside ONE single ```cpp block containing the entire updated "
            "program — NEVER emit a second ```cpp block.\n"
        )

    return f"""{system_base}
{instrucao_para(pergunta)}

FUNDAMENTAL RULE: NEVER invent TPZ class names or header names.
Use ONLY classes and headers that appear in the context provided below.

ABSOLUTE RULE ABOUT HEADERS: NEVER write #include "NeoPZ.h" — that file
DOES NOT EXIST and breaks compilation. There is NO single header that includes everything.
For EACH class, include its specific header. Examples:
  TPZGeoMesh        → #include "pzgmesh.h"
  TPZCompMesh       → #include "pzcmesh.h"
  TPZLinearAnalysis → #include "TPZLinearAnalysis.h"

Real TPZ classes related to this task (all of them exist in NeoPZ):
{classes_reais}

INSTRUCTIONS:
- Use only classes whose headers appear in the context
- Prefer the methods visible in the class declarations above; for the core classes
  (TPZGeoMesh, TPZGeoEl, TPZCompMesh, TPZCompEl, TPZMaterial, TPZLinearAnalysis) you may
  also use their real public methods that you know
- ALWAYS prefer the current NeoPZ API (e.g. TPZMatPoisson, std::function in
  SetForcingFunction) over the old API (TPZDummyFunction, TPZMatPoisson3d)
- Always include the specific #include lines needed
- Follow the patterns of the usage examples
- If you need your own class, derive it from the real NeoPZ class and do not
  give it a TPZ prefix
- If you are not sure about an exact name, still write the closest real call and say
  in ONE sentence after the code which call to check. NEVER comment a call out, never
  write TODO placeholders, dummy arguments like /* your type */ or functions that only
  return nullptr/0: every step the user asked for must be real, working code
- If the user asks for an EXPLANATION (e.g. "what is class X"), answer with
  didactic text; code only if it is a SHORT excerpt using the explained class
  itself. NEVER paste a complete program about another subject as an "example"
- If the user asks for code/a program, generate it with explanations of what each part does
- Combine explanatory text and code when it makes sense
- NEVER claim that the code you generated was compiled, tested or executed
  successfully — you did not compile anything. If the context documentation says
  that an example was verified, that applies to THAT example, not to yours
- Always answer in English

{contexto}{_formatar_historico(historico)}{bloco_extra}{aviso_pergunta}{instrucao_correcao}{lembrete_multiturno}

Task: {pergunta}

Answer:"""
