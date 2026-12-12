"""
Limpeza determinística da resposta final: remove texto interno do pipeline
que o modelo às vezes copia para a resposta depois de um retry ("The flagged
issue is…", "### Fixes applied", "from the provided context", comentários
"// TODO: check name"). O usuário não vê o retry nem o contexto, então esse
texto só confunde.

Mapeado nos logs das 3 rodadas do eval_integracoes (dez/2026). Cuidado com os
falsos positivos: "fixed-size", `std::fixed` e um "**Fix:**" que corrige o
bug do PRÓPRIO usuário não são vazamento.
"""
import re

_CERCA_RE = re.compile(r"(```[^\n]*\n.*?```)", re.DOTALL)

# Parágrafo de prosa que narra a correção do retry
_PARAGRAFO_RETRY_RE = re.compile(
    r"^\s*(?:The\s+flagged\s+(?:issues?|errors?|problems?|parts?)\b"
    r"|The\s+compiler\s+(?:could\s+not|couldn['’]t|rejected|complained)\b"
    r"|(?:The\s+)?(?:previous|earlier)\s+(?:code|answer|version)\s+(?:was|failed|had)\b)",
    re.IGNORECASE)
# Título "Fixes applied": o conteúdo costuma explicar o porquê de cada escolha
# (útil), mas o título narra o retry. Vira "Notes"; itens que só narram a
# troca (`a` → `b`) saem.
_TITULO_FIXES_RE = re.compile(
    r"^(#{1,6}\s*|\*\*)(?:Fixes|Corrections|Changes)\s+(?:applied|made)\b(:?)(\**)(:?)[ \t]*$",
    re.IGNORECASE | re.MULTILINE)
_ITEM_TROCA_RE = re.compile(
    r"^[ \t]*(?:[-*]|\d+\.)\s+[^\n]*`[^`\n]+`\**\s*(?:→|->|=>)\s*\**`[^`\n]+`[^\n]*\n?",
    re.MULTILINE)
_LINHA_INALTERADO_RE = re.compile(
    r"^[ \t]*Everything\s+else\s+(?:is|was|has\s+been)\s+(?:kept|left)\s+(?:unchanged|as\s+is)\.?[ \t]*\n?",
    re.IGNORECASE | re.MULTILINE)
_CONTEXTO_RE = re.compile(
    r"[ \t]*\b(?:from|in)\s+(?:the\s+)?(?:provided\s+|given\s+)?context\b",
    re.IGNORECASE)
# Citação das fontes internas: o usuário não vê a receita, o "API card" nem
# a seção "Common mistakes" que entraram no prompt. A linha que só cita a
# fonte sai; o prefixo "According to the documentation," sai e o resto fica.
_FONTE = (r"(?:(?:verified\s+|complete\s+|[\w-]+\s+)?recipe|API\s+card|documentation"
          r"|[\x22\u201c]?Common\s+mistakes[\x22\u201d]?\s+section|wiki|(?:NeoPZ\s+)?[\w-]+\s+note)")
_LINHA_CITA_FONTE_RE = re.compile(
    r"^[ \t]*This\s+is\s+(?:also\s+)?(?:documented|stated|described|explained|confirmed|shown|noted)"
    r"\b[^\n]*\b" + _FONTE + r"\b[^\n]*\n?",
    re.IGNORECASE | re.MULTILINE)
_PREFIXO_FONTE_RE = re.compile(
    r"\b(?:According\s+to|Per|As\s+(?:stated|shown|described)\s+in)\s+the\s+" + _FONTE + r",\s+(\S)",
    re.IGNORECASE)
_RAZAO_DOCUMENTADA_RE = re.compile(
    r"\bThe\s+reason\s+is\s+(?:documented|explained|described)\s+in\s+the\s+" + _FONTE + r"\s*:",
    re.IGNORECASE)
# Referência a uma fonte interna no meio da frase (rodada 6): "(see the
# complete recipe above for their setup)", ", following the verified
# multiphysics recipe", "following the patterns from the documentation",
# "the standard Poisson recipe". O resto da frase fica.
_FONTE_CURTA = r"(?:recipe|documentation|API\s+card|wiki)"
_PARENTESE_FONTE_RE = re.compile(
    r"[ \t]*\((?:see|as\s+in|from|cf\.)\s[^()\n]*?\b" + _FONTE_CURTA + r"\b[^()\n]*\)", re.IGNORECASE)
_SEGUINDO_FONTE_RE = re.compile(
    r",?[ \t]+(?:following|based\s+on|taken\s+from)\s+(?:the\s+)?(?:patterns?\s+(?:from|of|in)\s+the\s+)?"
    r"(?:[\w-]+\s+){0,3}?" + _FONTE_CURTA + r"\b", re.IGNORECASE)
_RECEITA_PADRAO_RE = re.compile(r"\b(standard|usual|same)\s+((?:[\w-]+\s+)?)recipe\b", re.IGNORECASE)
_KEY_FIX_RE = re.compile(r"\*\*Key\s+fix:?\*\*:?", re.IGNORECASE)
# Frase que descreve o que o contexto do prompt tem ou não tem ("the provided
# class declarations do not include...", "not visible in the headers"): o
# usuário não vê o contexto, então a frase inteira sai (rodada 5).
_SOBRE_CONTEXTO = (r"(?:provided|visible|given|exposed|retrieved)\s+(?:class\s+|`?[\w:]+`?\s+)?"
                   r"(?:declarations?|headers?|API|documents?)"
                   r"|not\s+(?:visible|present|shown|declared|included|available)\s+in\s+the\s+"
                   r"(?:\w+\s+)?(?:headers?|declarations?|context|API)")
_FRASE_CONTEXTO_RE = re.compile(
    r"(^|(?<=[.!?] ))(?:[^.!?\n]|[.!?](?!\s))*?(?:" + _SOBRE_CONTEXTO + r")"
    r"(?:[^.!?\n]|[.!?](?!\s))*(?:[.!?]+(?:[ \t]+|(?=\n)|$)|(?=\n)|$)",
    re.IGNORECASE | re.MULTILINE)
_COMENTARIO_CONTEXTO_RE = re.compile(
    r"^[ \t]*//[^\n]*(?:" + _SOBRE_CONTEXTO + r")[^\n]*\n", re.IGNORECASE | re.MULTILINE)
# Frase genérica "Check the exact signature of `X` in `h`." (rodada 7: no fim
# de metade das respostas, mesmo com o nome já validado). Só sai a frase
# inteira; a dúvida concreta ("I am not sure whether X takes...") fica.
_ASSINATURA_RE = re.compile(
    r"(?:^[ \t]*(?:[-*][ \t]+)?(?:\*\*(?:Note|Tip|Important):?\*\*:?[ \t]*)?\**|(?<=[.!?:)*`])[ \t]+\**)"
    r"(?:(?:Please\s+)?(?:Check|Verify|Confirm|Double-check)\s+the\s+exact\s+(?:[\w-]+\s+){0,3}?"
    r"(?:signatures?|member\s+names?|names?|header\s+paths?|argument\s+order|constructors?|overloads?)\b"
    r"|(?:Verifique|Confira|Confirme)\s+(?:a\s+assinatura|o\s+nome)(?:\s+exat[ao])?\b)"
    r"(?:`[^`\n]*`|[^.`\n]|\.(?=[\w/]))*\.\**[ \t]*",
    re.IGNORECASE | re.MULTILINE)
_ITEM_VAZIO_RE = re.compile(r"^[ \t]*(?:[-*]|\d+\.)[ \t]*\n", re.MULTILINE)
_TODO_LINHA_RE = re.compile(r"^[ \t]*//[ \t]*TODO:?\s*check\s+name\b[^\n]*\n", re.IGNORECASE | re.MULTILINE)
_TODO_FIM_RE = re.compile(r"[ \t]*//[ \t]*TODO:?\s*check\s+name\b[^\n]*", re.IGNORECASE)


def _limpar_prosa(texto: str, inicio: bool) -> str:
    if _TITULO_FIXES_RE.search(texto):
        texto = _TITULO_FIXES_RE.sub(lambda m: f"{m.group(1)}Notes{m.group(2)}{m.group(3)}{m.group(4)}", texto)
        texto = _ITEM_TROCA_RE.sub("", texto)
    texto = _LINHA_INALTERADO_RE.sub("", texto)
    texto = _FRASE_CONTEXTO_RE.sub(lambda m: m.group(1), texto)
    texto = _ASSINATURA_RE.sub("", texto)
    texto = _ITEM_VAZIO_RE.sub("", texto)
    texto = _CONTEXTO_RE.sub("", texto)
    texto = _LINHA_CITA_FONTE_RE.sub("", texto)
    texto = _PREFIXO_FONTE_RE.sub(lambda m: m.group(1).upper(), texto)
    texto = _RAZAO_DOCUMENTADA_RE.sub("The reason:", texto)
    texto = _KEY_FIX_RE.sub("**Important:**", texto)
    texto = _PARENTESE_FONTE_RE.sub("", texto)
    texto = _SEGUINDO_FONTE_RE.sub("", texto)
    texto = _RECEITA_PADRAO_RE.sub(lambda m: f"{m.group(1)} {m.group(2)}setup", texto)
    texto = re.sub(r"[ \t]+$", "", texto, flags=re.MULTILINE)
    if inicio:
        # só os parágrafos do começo (antes do primeiro código) narram o retry
        paragrafos = re.split(r"(\n\s*\n)", texto)
        while paragrafos and (not paragrafos[0].strip() or _PARAGRAFO_RETRY_RE.match(paragrafos[0])):
            removido = paragrafos.pop(0)
            if paragrafos and not paragrafos[0].strip():
                paragrafos.pop(0)
            if not removido.strip():
                continue
        texto = "".join(paragrafos)
    return texto


def _limpar_codigo(bloco: str) -> str:
    bloco = _TODO_LINHA_RE.sub("", bloco)
    bloco = _COMENTARIO_CONTEXTO_RE.sub("", bloco)
    return _TODO_FIM_RE.sub("", bloco)


def limpar_vazamentos(resposta: str) -> str:
    """Remove da resposta final o texto interno do pipeline. Prosa e código
    são tratados à parte: no código só sai o comentário `// TODO: check name`."""
    if not resposta:
        return resposta
    partes = _CERCA_RE.split(resposta)
    saida = []
    for i, parte in enumerate(partes):
        if parte.startswith("```"):
            saida.append(_limpar_codigo(parte))
        else:
            saida.append(_limpar_prosa(parte, inicio=(i == 0)))
    limpo = "".join(saida)
    limpo = re.sub(r"\n{3,}", "\n\n", limpo).strip()
    return limpo + ("\n" if resposta.endswith("\n") else "") if limpo else resposta


# Dúvida sobre a FORMA da API ("I am not sure whether X is public / takes the
# order as 2nd argument / is declared in Y.h"). Rodada 8: 15 de 122 respostas,
# quase sempre sobre nomes que a validação já tinha confirmado. Quando a
# resposta passou na validação (e compilou, se era compilável), a dúvida é
# ruído e sai; dúvida sobre COMPORTAMENTO (convenção de sinal, o que um método
# exige da malha) fica.
_DUVIDA_RE = re.compile(
    r"(?:(?<=\n)|^|(?<=[.!?)])[ \t]+)[ \t]*(?:\*\*[^*\n]{1,30}:?\*\*:?[ \t]*)?"
    r"(?:I\s+am|I['’]m)\s+not\s+(?:sure|certain)\s+(?:whether|if|which|how)\b"
    r"(?:`[^`\n]*`|[^.`\n]|\.(?=[\w/]))*\.?[ \t]*",
    re.IGNORECASE)
_FORMA_DA_API_RE = re.compile(
    r"\b(?:public|private|protected|declared|accessor|getter|setter|signature|overload|"
    r"argument|parameter|takes|returns?\s+a\s+(?:reference|value|pointer)|include\s+path|header|"
    r"inherited|member|method\s+of|exposes|is\s+a\s+(?:static|virtual))\b",
    re.IGNORECASE)


def remover_duvidas_de_api(resposta: str) -> str:
    """Tira as frases "I am not sure whether ..." sobre a forma da API, só na
    prosa. Chamar apenas para respostas que passaram na validação."""
    if not resposta or "not sure" not in resposta.lower() and "not certain" not in resposta.lower():
        return resposta
    partes = _CERCA_RE.split(resposta)
    for i, parte in enumerate(partes):
        if not parte.startswith("```"):
            partes[i] = _DUVIDA_RE.sub(
                lambda m: "" if _FORMA_DA_API_RE.search(m.group(0)) else m.group(0), parte)
    limpo = re.sub(r"\n{3,}", "\n\n", "".join(partes)).strip()
    return limpo + ("\n" if resposta.endswith("\n") else "") if limpo else resposta
