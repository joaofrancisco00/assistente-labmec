"""
Detecção de código-esqueleto: código que compila e roda, mas não faz o que foi
pedido porque o passo difícil virou placeholder.

Rodada 6: quando o prompt deixou de permitir a recusa, o modelo passou a
entregar esse tipo de código no lugar dela (busca do elemento comentada,
função que só devolve nullptr, Contribute com `STATE dphi_i = 0.`, argumento
`/* your type */`). Como compila e roda, nem o compilador nem o executor
percebem; o usuário recebe algo que parece pronto. Aqui isso vira um problema
de validação: a tentativa é refeita com o motivo, e se sobrar na última a
resposta ganha um aviso (pipeline._anotar_falha_final).

Cuidado com os falsos positivos, todos vistos nas respostas boas das rodadas
5 e 6: uma alternativa comentada depois de "// or:" (gRefDBase), uma chamada
comentada com o motivo ao lado (`// an.Foo(); // would fail`), o marcador
`// TODO: check name` ao fim de uma chamada real, e `return 0;` do main.
"""
import re

_CERCA_RE = re.compile(r"```[^\n]*\n(.*?)```", re.DOTALL)

# Comentário de linha inteira com TODO/FIXME (o "TODO: check name" ao fim de
# uma chamada real não conta: a chamada está lá).
_TODO_RE = re.compile(r"^[ \t]*(?://|/\*)[ \t]*(?:TODO|FIXME)\b(?![ \t:]*check\s+name\b)[^\n]*",
                      re.IGNORECASE | re.MULTILINE)
# Chamada de método comentada que forma um comando completo: "// obj->Metodo(...);"
# ou "// if (gel->IsInside(...)) {...}". Sem comentário depois do ';' (que
# explicaria por que a chamada está desligada).
_CHAMADA_COMENTADA_RE = re.compile(
    r"^[ \t]*//[ \t]*((?:if\s*\(\s*)?[A-Za-z_][\w\[\]]*\s*(?:->|\.|::)\s*[A-Za-z_]\w*\s*\([^\n]*?[;}])[ \t]*$",
    re.MULTILINE)
_ALTERNATIVA_RE = re.compile(r"\b(?:or|alternative(?:ly)?|optional(?:ly)?|instead|e\.g\.|example)\b",
                             re.IGNORECASE)
# Argumento que é só um comentário: SetHybridType(/* your hybridization type */)
_ARG_COMENTARIO_RE = re.compile(r"\b[A-Za-z_]\w*\s*\(\s*/\*[^*]*\*/\s*\)")
# Função (não main) cujo corpo é só comentários + return nulo.
_FUNCAO_VAZIA_RE = re.compile(
    r"\b([A-Za-z_]\w*)\s*\([^;{}()]*(?:\([^()]*\)[^;{}()]*)*\)\s*(?:const\s*)?(?:override\s*)?\{"
    r"((?:\s*//[^\n]*\n)*)\s*return\s+(nullptr|NULL|0|0\.0*|\{\s*\}|[A-Za-z_]\w*\s*\(\s*\))\s*;\s*\}")
# Variável de shape declarada como zero e nunca atribuída de novo.
_SHAPE_ZERO_RE = re.compile(
    r"\b(?:STATE|REAL|double|float)\s+(\w*(?:phi|shape)\w*)\s*=\s*0(?:\.0*)?\s*;", re.IGNORECASE)

_PALAVRAS_RESERVADAS = {"if", "for", "while", "switch", "catch", "main", "return", "sizeof"}


def _blocos_cpp(resposta: str) -> list[str]:
    return [b for b in _CERCA_RE.findall(resposta or "") if "(" in b]


def _linha_anterior(codigo: str, pos: int) -> str:
    antes = codigo[:pos].rstrip("\n").splitlines()
    return antes[-1] if antes else ""


def detectar_esqueleto(resposta: str) -> list[str]:
    """Lista os sinais de placeholder no código da resposta (vazia se não há)."""
    achados = []
    for codigo in _blocos_cpp(resposta):
        for m in _TODO_RE.finditer(codigo):
            achados.append(f"placeholder comment `{m.group(0).strip()[:70]}`")
        for m in _CHAMADA_COMENTADA_RE.finditer(codigo):
            chamada = m.group(1).strip()
            anterior = _linha_anterior(codigo, m.start())
            if anterior.lstrip().startswith("//") and _ALTERNATIVA_RE.search(anterior):
                continue
            nome = re.search(r"(?:->|\.|::)\s*([A-Za-z_]\w*)\s*\(", chamada)
            sem_comentario = re.sub(r"//[^\n]*", "", codigo)
            if nome and re.search(r"(?:->|\.|::)\s*" + re.escape(nome.group(1)) + r"\s*\(", sem_comentario):
                continue
            achados.append(f"commented-out call `{chamada[:70]}`")
        for m in _ARG_COMENTARIO_RE.finditer(codigo):
            achados.append(f"placeholder argument `{m.group(0)[:70]}`")
        for m in _FUNCAO_VAZIA_RE.finditer(codigo):
            # `return 0;` sozinho pode ser legítimo (VariableIndex, ClassId de
            # teste); só conta com ponteiro nulo ou com um comentário no corpo.
            if m.group(1) not in _PALAVRAS_RESERVADAS and (m.group(3) in ("nullptr", "NULL")
                                                           or m.group(2).strip()):
                achados.append(f"function `{m.group(1)}` only returns a dummy value")
        for m in _SHAPE_ZERO_RE.finditer(codigo):
            nome = m.group(1)
            atribuicoes = re.findall(r"\b" + re.escape(nome) + r"\s*(?:[+\-*/]?=)(?!=)", codigo)
            por_referencia = re.search(r"[(,]\s*" + re.escape(nome) + r"\s*[,)]", codigo[m.end():])
            if len(atribuicoes) <= 1 and not por_referencia:
                achados.append(f"`{nome}` is set to 0 and never computed")
    vistos, unicos = set(), []
    for a in achados:
        if a not in vistos:
            vistos.add(a)
            unicos.append(a)
    return unicos


def mensagem_retry(achados: list[str]) -> str:
    """Erro para a próxima tentativa (entra em erros_semanticos)."""
    return ("The code is a skeleton, not a working implementation: "
            + "; ".join(achados[:5])
            + ". Write the real NeoPZ calls for every step the user asked for (for example "
              "TPZGeoMesh::FindElement and TPZCompEl::Solution to evaluate at a point, "
              "data.phi / data.dphix inside Contribute). Never comment calls out, never leave "
              "TODO markers or functions that only return nullptr/0. If you are unsure about "
              "one call, still write the closest real call and flag it in ONE sentence of prose "
              "after the code.")
