"""
Parser inteligente para headers C++ do NeoPZ.
Extrai declarações de classe completas em vez de cortar aleatoriamente.
"""
import re
from pathlib import Path
from dataclasses import dataclass, field


@dataclass
class ClassChunk:
    class_name: str
    file_path: str
    content: str
    methods: list = field(default_factory=list)

    def to_text(self) -> str:
        """Formata o chunk para indexação."""
        lines = [
            f"// === CLASSE: {self.class_name} ===",
            f"// Arquivo: {self.file_path}",
        ]
        if self.methods:
            nomes = [m["name"] if isinstance(m, dict) else m for m in self.methods[:10]]
            lines.append(f"// Métodos públicos: {', '.join(nomes)}")
        lines.append("")
        lines.append(self.content)
        return "\n".join(lines)


# ── Funções auxiliares de parsing ─────────────────────────────────────────────

def _find_matching_brace(text: str, start: int) -> int:
    """Encontra a chave de fechamento correspondente à abertura em `start`."""
    depth = 0
    i = start
    in_line_comment = False
    in_block_comment = False
    in_string = False

    while i < len(text):
        c = text[i]
        nc = text[i + 1] if i + 1 < len(text) else ''

        if in_line_comment:
            if c == '\n':
                in_line_comment = False
        elif in_block_comment:
            if c == '*' and nc == '/':
                in_block_comment = False
                i += 1
        elif in_string:
            if c == '"' and (i == 0 or text[i - 1] != '\\'):
                in_string = False
        elif c == '/' and nc == '/':
            in_line_comment = True
        elif c == '/' and nc == '*':
            in_block_comment = True
        elif c == '"':
            in_string = True
        elif c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                return i

        i += 1

    return len(text) - 1


def _extract_public_section(header_line: str, body: str) -> str:
    """Extrai apenas a seção pública da classe."""
    parts = re.split(r'\n\s*(public|protected|private)\s*:', body)

    public_parts = []
    current = "private"  # padrão C++ para `class`

    for part in parts:
        stripped = part.strip()
        if stripped in ('public', 'protected', 'private'):
            current = stripped
        elif current == 'public' and stripped:
            public_parts.append(stripped)

    if public_parts:
        content = '\n'.join(public_parts)
        return f"{header_line} {{\npublic:\n{content}\n}};"

    # struct é público por padrão — retorna o corpo direto
    return f"{header_line} {{\n{body[:1200]}\n}};"


_METHOD_BLACKLIST = {'if', 'while', 'for', 'switch', 'return', 'else', 'do',
                     'template', 'typename', 'decltype', 'sizeof', 'operator'}

# Só encontra o INÍCIO de uma possível declaração de método (prefixo de tipo +
# nome + '('). O que vem depois do '(' é resolvido por _scan_matching_paren,
# não por regex — parâmetros do tipo std::function<void(...)> têm parênteses
# ANINHADOS, e um regex ingênuo tipo `\([^;{)]*\)` (que para no primeiro ')')
# corta a assinatura no meio e perde o método inteiro. Isso já aconteceu de
# verdade aqui: `SetExact(std::function<void (...)> f, int pOrder=1)` ficava
# invisível à whitelist com o regex antigo, e SetExact é usado no tutorial
# mais básico do NeoPZ — teria virado outro falso positivo de alucinação.
#
# O separador antes do nome é [\s*&]+ (não \s+): no estilo dominante do NeoPZ
# o asterisco/& fica COLADO no nome (`TPZGeoMesh *CreateGeoMeshOnGrid(...)`,
# `TPZFMatrix<STATE> &Solution()`), e com \s+ essas declarações não casavam —
# métodos reais (e comuns) ficavam fora da whitelist e viravam falso positivo
# de alucinação, mesmo problema do SetExact acima.
_METHOD_NAME_START_RE = re.compile(
    r'(?:virtual\s+|static\s+|explicit\s+|inline\s+)*'
    r'[\w:<>*&\s,~]+[\s*&]+(~?[a-zA-Z]\w*)\s*\(',
    re.MULTILINE
)


def _scan_matching_paren(text: str, open_pos: int) -> int:
    """Encontra o ')' que fecha o '(' em open_pos, respeitando aninhamento
    (necessário para assinaturas com std::function<...>, ponteiros de função,
    etc, que têm parênteses dentro dos parênteses dos parâmetros)."""
    depth = 0
    i = open_pos
    n = len(text)
    in_string = False
    while i < n:
        c = text[i]
        if in_string:
            if c == '"' and text[i - 1] != '\\':
                in_string = False
        elif c == '"':
            in_string = True
        elif c == '(':
            depth += 1
        elif c == ')':
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


# O que pode vir logo depois do ')' de uma declaração de método real:
# 'const', 'override', '= 0' (pura virtual), e então ';' (declaração pura) ou
# '{' (definida inline no header, comum em getters/setters simples do NeoPZ).
_METHOD_TAIL_RE = re.compile(r'\s*(?:const\s*)?(?:override\s*)?(?:=\s*0\s*)?[;{]')


def _parse_arity(args_str: str) -> tuple[int, int]:
    args_str = args_str.strip()
    if not args_str or args_str == "void":
        return 0, 0
    
    depth = 0
    total_args = 1
    defaults = 0
    
    i = 0
    n = len(args_str)
    has_default = False
    
    while i < n:
        c = args_str[i]
        if c == '-' and args_str.startswith('->', i):
            i += 2  # `mat->CreateBC(...)`: a seta não fecha um `<`
            continue
        if c in '<([{':
            depth += 1
        elif c in '>)]}':
            depth = max(0, depth - 1)
        elif c == ',' and depth == 0:
            total_args += 1
            if has_default:
                defaults += 1
                has_default = False
        elif c == '=' and depth == 0:
            has_default = True
        i += 1
        
    if has_default:
        defaults += 1
        
    return total_args - defaults, total_args

_PREFIXO_EXPRESSAO_RE = re.compile(r'\b(?:return|new|delete|throw|case|else)\s+$')


def _extract_method_names(content: str) -> list[dict]:
    """Extrai nomes e assinaturas de métodos (declarações puras + definidas inline no header),
    com parênteses de parâmetros corretamente balanceados (ver _scan_matching_paren)."""
    methods = {}
    for m in _METHOD_NAME_START_RE.finditer(content):
        name = m.group(1).strip()
        if not name or name in _METHOD_BLACKLIST or name[0].isdigit():
            continue
        # Ignora chamadas dentro de corpos inline (ex.: `return new TPZFoo(*this);`)
        prefixo_antes_nome = content[m.start():m.start(1)]
        if _PREFIXO_EXPRESSAO_RE.search(prefixo_antes_nome):
            continue
        paren_open = m.end() - 1  # último char do match é sempre o '(' literal
        paren_close = _scan_matching_paren(content, paren_open)
        if paren_close == -1:
            continue
        tail = content[paren_close + 1:paren_close + 60]
        if not _METHOD_TAIL_RE.match(tail):
            continue
            
        args_str = content[paren_open + 1:paren_close]
        min_a, max_a = _parse_arity(args_str)
        # Assinatura normalizada em uma linha, verbatim do header — anexada à
        # msg de erro de aridade para o modelo corrigir a chamada no retry.
        sig = f"{name}({' '.join(args_str.split())})"

        if name in methods:
            methods[name]["min_args"] = min(methods[name]["min_args"], min_a)
            methods[name]["max_args"] = max(methods[name]["max_args"], max_a)
            sigs = methods[name]["sigs"]
            if sig not in sigs and len(sigs) < 6:
                sigs.append(sig)
        else:
            methods[name] = {"name": name, "min_args": min_a,
                             "max_args": max_a, "sigs": [sig]}
            
    return list(methods.values())


# ── Declarações que NÃO são class/struct (mesmo bug, escopo maior) ──────────────
#
# O NeoPZ também expõe API pública via `namespace TPZxxx { ... }` (ex:
# TPZGeoMeshTools::CreateGeoMeshOnGrid, a forma padrão de criar uma malha —
# literalmente o primeiro passo de qualquer tutorial), além de `using X = ...`,
# `typedef ... X;` e `enum (class) X`. Um regex que só reconhece class/struct
# trata todos esses nomes reais como inexistentes.

_NAMESPACE_DECL_RE = re.compile(r'\bnamespace\s+(TPZ\w+)\s*\{')
_USING_ALIAS_TPZ_RE = re.compile(r'\busing\s+(TPZ\w+)\s*=')
_TYPEDEF_TPZ_RE = re.compile(r'\btypedef\b[^;{}]*?\b(TPZ\w+)\s*;')
_ENUM_TPZ_RE = re.compile(r'\benum(?:\s+class)?\s+(TPZ\w+)\b')


def _find_extra_tpz_declarations(content: str) -> set:
    """Nomes TPZxxx declarados via namespace/using/typedef/enum (não class/struct)."""
    names = set()
    names.update(_NAMESPACE_DECL_RE.findall(content))
    names.update(_USING_ALIAS_TPZ_RE.findall(content))
    names.update(_TYPEDEF_TPZ_RE.findall(content))
    names.update(_ENUM_TPZ_RE.findall(content))
    return names


def _extract_simple_tpz_declarations(content: str, filepath: Path) -> list:
    """
    Gera ClassChunk leves para using/typedef/enum com prefixo TPZ — não têm
    corpo de classe (using/typedef nunca têm; enum às vezes tem um bloco de
    valores), então não passam pela lógica de seção pública/protegida/privada,
    só pegam a própria linha/bloco da declaração como conteúdo.
    """
    chunks = []
    seen = set()

    for m in re.finditer(r'(?:^|\n)[ \t]*using\s+TPZ\w+\s*=[^;]+;', content, re.MULTILINE):
        name_m = _USING_ALIAS_TPZ_RE.search(m.group(0))
        if not name_m or name_m.group(1) in seen:
            continue
        seen.add(name_m.group(1))
        chunks.append(ClassChunk(class_name=name_m.group(1), file_path=str(filepath),
                                  content=m.group(0).strip(), methods=[]))

    for m in re.finditer(r'(?:^|\n)[ \t]*typedef\b[^;{}]*;', content, re.MULTILINE):
        name_m = _TYPEDEF_TPZ_RE.search(m.group(0))
        if not name_m or name_m.group(1) in seen:
            continue
        seen.add(name_m.group(1))
        chunks.append(ClassChunk(class_name=name_m.group(1), file_path=str(filepath),
                                  content=m.group(0).strip(), methods=[]))

    for m in re.finditer(r'\benum(?:\s+class)?\s+TPZ\w+\b', content):
        name_m = _ENUM_TPZ_RE.search(m.group(0))
        if not name_m or name_m.group(1) in seen:
            continue
        brace_pos = content.find('{', m.start())
        semi_pos = content.find(';', m.start())
        if brace_pos != -1 and (semi_pos == -1 or brace_pos < semi_pos):
            end_pos = _find_matching_brace(content, brace_pos)
            text = content[m.start():end_pos + 1].strip() + ";"
        elif semi_pos != -1:
            text = content[m.start():semi_pos + 1].strip()
        else:
            continue
        seen.add(name_m.group(1))
        chunks.append(ClassChunk(class_name=name_m.group(1), file_path=str(filepath),
                                  content=text, methods=[]))

    return chunks


# ── API pública ────────────────────────────────────────────────────────────────

# Diretórios do NeoPZ que contêm a API ANTIGA (pré-refatoração de materiais)
# ou código de benchmark. Compartilhado entre indexer (exclui do retrieval) e
# pipeline (segundo nível da whitelist: existir ali não é alucinação, mas gera
# aviso "prefira a API atual").
DIRS_LEGADO = ("needrefactor", "PerfTests")


def _eh_legado(filepath: Path) -> bool:
    return any(d in filepath.parts for d in DIRS_LEGADO)


def extract_classes_from_header(filepath: Path) -> list:
    """
    Extrai todas as declarações TPZxxx de um arquivo .h — classes, structs,
    namespaces (ex: TPZGeoMeshTools), e também using/typedef/enum (via
    _extract_simple_tpz_declarations). Retorna uma lista de ClassChunk — um
    por declaração encontrada.
    """
    try:
        content = filepath.read_text(encoding='utf-8', errors='replace')
    except Exception:
        return []

    # Encontra declarações de classe/struct/namespace com prefixo TPZ.
    # namespace entra aqui (não em _extract_simple_tpz_declarations) porque,
    # como class/struct, tem um corpo com chaves que vale a pena extrair
    # (ex: as assinaturas de função dentro de `namespace TPZGeoMeshTools {}`).
    class_pattern = re.compile(
        r'(?:^|\n)[ \t]*(?:template\s*<[^>]*>\s*)?'
        r'((class|struct|namespace)\s+(TPZ\w+)[^{;]*)',
        re.MULTILINE
    )

    chunks = []
    for match in class_pattern.finditer(content):
        header_line = match.group(1).strip()
        kind = match.group(2)
        class_name = match.group(3)

        # Encontra a chave de abertura
        brace_pos = content.find('{', match.start())
        if brace_pos == -1:
            continue

        # Ignora forward declarations (tem ';' entre a declaração e '{')
        if ';' in content[match.end():brace_pos]:
            continue

        end_pos = _find_matching_brace(content, brace_pos)
        body = content[brace_pos + 1:end_pos]

        if kind == "namespace":
            # namespace não tem public:/private: — indexa o corpo direto
            clean_body = body.strip()
            if len(clean_body) > 2500:
                clean_body = clean_body[:2500] + "\n    // ... (truncado)"
            clean = f"{header_line} {{\n{clean_body}\n}}"
        else:
            clean = _extract_public_section(header_line, body)
            if len(clean) > 2500:
                clean = clean[:2500] + "\n    // ... (truncado)"

        methods = _extract_method_names(body)

        chunks.append(ClassChunk(
            class_name=class_name,
            file_path=str(filepath),
            content=clean,
            methods=methods  # lista completa; to_text() trunca só para exibição
        ))

    chunks.extend(_extract_simple_tpz_declarations(content, filepath))

    return chunks


def build_tiered_class_whitelist(base_path: Path) -> tuple:
    """
    Varre todos os .h e retorna (todas, apenas_legado):
      - todas: todos os nomes TPZ reais — a validação continua permissiva
        (classe do legado EXISTE, não é alucinação);
      - apenas_legado: classes cujas declarações estão TODAS em DIRS_LEGADO —
        segundo nível da whitelist, usado pelo pipeline para avisar "prefira
        a API atual" sem bloquear nem forçar retry. Uma classe declarada nos
        dois lugares (ex: forward declaration num header legado) NÃO entra
        aqui — na dúvida, menos aviso é o lado seguro.
    """
    atuais, legado = set(), set()
    for h_file in base_path.rglob("*.h"):
        try:
            content = h_file.read_text(encoding='utf-8', errors='replace')
        except Exception:
            continue
        found = set(re.findall(r'\b(?:class|struct)\s+(TPZ\w+)', content))
        found.update(_find_extra_tpz_declarations(content))
        destino = legado if _eh_legado(h_file) else atuais
        destino.update(found)
    return atuais | legado, legado - atuais


def build_class_whitelist(base_path: Path) -> set:
    """
    Varre todos os .h e retorna o conjunto de nomes TPZ reais — classes,
    structs, namespaces (ex: TPZGeoMeshTools), aliases `using`/`typedef` e
    enums. Usado pelo indexer para criar a whitelist de validação.
    """
    return build_tiered_class_whitelist(base_path)[0]


def build_header_whitelist(base_path: Path) -> set:
    """
    Varre todos os .h e retorna o conjunto de nomes de headers reais.
    Ex: {'pzcmesh.h', 'pzgmesh.h', 'TPZLinearAnalysis.h', ...}
    Usado pelo indexer para criar a whitelist de validação de #include.
    """
    headers = set()
    for h_file in base_path.rglob("*.h"):
        headers.add(h_file.name)
    return headers


_ENUM_DECL_RE = re.compile(
    r'\benum\s+(?:class\s+|struct\s+)?([A-Za-z_]\w*)\s*(?::\s*[\w:\s]+?)?\{([^{}]*)\}', re.DOTALL)
_ENUM_TOKEN_RE = re.compile(
    r'/\*(.*?)\*/|//([^\n]*)|([A-Za-z_]\w*)(\s*=\s*[^,{}]*?(?=,|//|/\*|$))?', re.DOTALL)
_ENUM_NOME_MINIMO = 4


def _limpar_comentario_enum(texto: str) -> str:
    texto = re.sub(r'^[\s*!</]+', '', texto.strip())
    texto = re.sub(r'@\w+\s*', '', texto)
    return " ".join(texto.split())[:80]


_ESCOPO_RE = re.compile(r'(?<!enum )\b(?:class|struct|namespace)\s+([A-Za-z_]\w*)[^;{}()]*\{')


def _escopos(content: str) -> list:
    escopos = []
    for m in _ESCOPO_RE.finditer(content):
        abre = m.end() - 1
        fecha = _find_matching_brace(content, abre)
        if fecha != -1:
            escopos.append((abre, fecha, m.group(1)))
    return escopos


def _qualificar(nome: str, pos: int, escopos: list) -> str:
    externos = sorted((e for e in escopos if e[0] < pos < e[1]), key=lambda e: e[0])
    return "::".join([e[2] for e in externos] + [nome])


def extract_enum_values(content: str) -> dict:
    enums = {}
    escopos = _escopos(content)
    for decl in _ENUM_DECL_RE.finditer(content):
        nome, corpo = _qualificar(decl.group(1), decl.start(), escopos), decl.group(2)
        valores, fim_ultimo = [], None
        comentario_pendente = ""
        for tok in _ENUM_TOKEN_RE.finditer(corpo):
            comentario = tok.group(1) if tok.group(1) is not None else tok.group(2)
            if comentario is not None:
                texto = _limpar_comentario_enum(comentario)
                mesma_linha = (fim_ultimo is not None
                               and "\n" not in corpo[fim_ultimo:tok.start()])
                if mesma_linha and valores and not valores[-1][1]:
                    valores[-1][1] = texto
                else:
                    comentario_pendente = texto
            elif tok.group(3):
                valores.append([tok.group(3), comentario_pendente])
                comentario_pendente = ""
                fim_ultimo = tok.end()
        if valores:
            enums[nome] = [tuple(v) for v in valores]
    return enums


def build_enum_values_index(base_path: Path) -> dict:
    declaracoes = {}
    for h_file in sorted(base_path.rglob("*.h")):
        try:
            content = h_file.read_text(encoding='utf-8', errors='replace')
        except Exception:
            continue
        for nome, valores in extract_enum_values(content).items():
            declaracoes.setdefault(nome, []).append(valores)
    indice = {}
    for nome, versoes in declaracoes.items():
        nomes_por_versao = {tuple(v for v, _ in valores) for valores in versoes}
        if len(nome) >= _ENUM_NOME_MINIMO and len(nomes_por_versao) == 1:
            indice[nome] = [list(v) for v in versoes[0]]
    return indice


def build_class_namespace_index(base_path: Path) -> dict:
    """Varre os .h e retorna {classe: "namespace"} para as classes TPZ que
    vivem DENTRO de um namespace (pzgeom::TPZGeoQuad, pzshape::TPZShapeQuad,
    etc) — o modelo escreve o nome pelado e o g++ responde "'TPZGeoQuad' was
    not declared; did you mean 'pzgeom::TPZGeoQuad'".

    Uma classe só entra se TODAS as suas declarações estiverem no MESMO
    namespace: quem aparece no escopo global ("") ou em dois namespaces
    (ex: TPZGeoMesh — declarada globalmente e como forward-decl dentro de
    pzinternal) é ambígua e fica de fora — na dúvida, não corrigir é o lado
    seguro.
    """
    namespaces_por_classe: dict = {}
    for h_file in base_path.rglob("*.h"):
        if _eh_legado(h_file):
            continue
        try:
            content = h_file.read_text(encoding='utf-8', errors='replace')
        except Exception:
            continue
        # _escopos pega class/struct/namespace — só os de namespace interessam
        escopos = [(a, f, n) for a, f, n in _escopos(content)
                   if re.search(r'\bnamespace\s+' + re.escape(n) + r'\b',
                                content[max(0, a - 80):a + 1])]
        for m in re.finditer(r'\b(?:class|struct)\s+(TPZ\w+)\b', content):
            q = _qualificar(m.group(1), m.start(), escopos)
            ns = q.rsplit("::", 1)[0] if "::" in q else ""
            namespaces_por_classe.setdefault(m.group(1), set()).add(ns)
    return {cls: nss.pop() for cls, nss in namespaces_por_classe.items()
            if len(nss) == 1 and nss != {""}}


_USO_ENUM_RE = re.compile(r'(?<![\w:])(?=([A-Za-z_]\w*)\s*::\s*([A-Za-z_]\w*)\b)')


def find_enum_value_uses(code: str, enum_index: dict) -> list:
    usos = []
    for m in _USO_ENUM_RE.finditer(code):
        enum, valor = m.group(1), m.group(2)
        if enum in enum_index:
            usos.append((enum, valor))
    return usos


# Comentário OU string literal — as strings precisam entrar no mesmo token para
# que um "http://..." (ou um // dentro de aspas) não seja confundido com
# comentário. Strings são preservadas; comentários viram "".
_COMENTARIO_OU_STRING_RE = re.compile(
    r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|//[^\n]*|/\*.*?\*/', re.DOTALL)


def remover_comentarios(code: str) -> str:
    """Remove comentários // e /* */ de um trecho de código, preservando
    string literals (sem virar lexer completo — só o suficiente para que uma
    URL ou um // dentro de aspas não seja comido)."""
    return _COMENTARIO_OU_STRING_RE.sub(
        lambda m: "" if m.group(0).startswith("/") else m.group(0), code)


# Definição com corpo: `class|struct TPZxxx [final] [: bases] {`.
# Forward declarations (`class TPZFoo;`) não casam — o `{` é obrigatório e
# a lista de bases não atravessa `;`.
_DEF_CLASSE_TPZ_RE = re.compile(
    r'\b(?:class|struct)\s+(TPZ\w+)\s*(?:final\s*)?'
    r'(?:\:\s*([^{;]+?))?\s*\{')


def find_defined_tpz_classes(code: str) -> dict:
    """Classes TPZxxx que a própria resposta DEFINE (com corpo), não só usa.
    Retorna {nome: {"bases": [nomes normalizados], "metodos": [dicts]}} —
    insumo de _classificar_classes_definidas para separar "classe do
    usuário" (derivada de classe real) de fachada alucinada."""
    fonte = remover_comentarios(code)
    definidas = {}
    for m in _DEF_CLASSE_TPZ_RE.finditer(fonte):
        nome, lista = m.group(1), m.group(2)
        abre = m.end() - 1
        fecha = _find_matching_brace(fonte, abre)
        corpo = fonte[abre + 1:fecha]
        definidas[nome] = {"bases": _bases_com_interfaces(lista),
                           "metodos": _extract_method_names(corpo)}
    return definidas


def find_tpz_classes_in_code(code: str) -> set:
    """Extrai todos os identificadores TPZxxx usados em um trecho de código.
    Comentários e linhas de #include não contam — uma classe só citada num
    comentário ou no nome do header (ex: "TPZEnumApproxFamily.h", header de
    enum sem classe) não é uso."""
    sem_includes = re.sub(r'^\s*#\s*include\s*[<"][^>"]+[>"]', '',
                          remover_comentarios(code), flags=re.M)
    return set(re.findall(r'\bTPZ[A-Z]\w+', sem_includes))


_LICENCA_TOPO_RE = re.compile(
    r'^\s*(?:/\*.*?\*/\s*|(?://[^\n]*\n)+)+',
    re.DOTALL,
)
_CTOR_VAZIO_RE = re.compile(
    r'(?:template\s*<[^>]*>\s*)?'
    r'\b[\w:<>~]+\s*::\s*~?\w+\s*\([^;{}]*\)\s*(?::\s*[^{;]+)?\{\s*\}'
)


def clean_cpp_example(content: str) -> str:
    """Remove cabeçalhos de licença no topo do .cpp e declarações estáticas de
    TPZLogger que poluem chunks de exemplo."""
    m = _LICENCA_TOPO_RE.match(content)
    if m and any(k in m.group(0) for k in (
        "PZ environment", "Universidade Estadual de Campinas",
        "GNU General Public License", "Copyright",
    )):
        content = content[m.end():]
    content = re.sub(
        r'^\s*static\s+TPZLogger\s+\w+\s*\([^;]*\)\s*;\s*$',
        '',
        content,
        flags=re.M,
    )
    return content.lstrip()


def reattach_orphan_signatures(chunks: list[str]) -> list[str]:
    """Reanexa assinaturas de função/método que ficaram órfãs no fim de um chunk
    enquanto o corpo `{ ... }` ficou no início do chunk seguinte."""
    if not chunks:
        return []
    out = list(chunks)
    for i in range(len(out)):
        chunk = out[i].rstrip()
        # Procura o último ';' ou '}' fora de uma assinatura pendente no final do chunk
        ult_delim = max(chunk.rfind(';'), chunk.rfind('}'))
        if ult_delim == -1 or ult_delim >= len(chunk) - 1:
            continue
        tail = chunk[ult_delim + 1:].strip()
        # Assinatura órfã no fim do chunk: tem '(' e ')' mas nenhuma '{'
        if not tail or '(' not in tail or ')' not in tail or '{' in tail:
            continue
        if tail.startswith('#'):
            continue
        # Remove a assinatura órfã sem corpo do final do chunk i (se sobrar conteúdo útil antes)
        prefixo = chunk[:ult_delim + 1].rstrip()
        if prefixo and len(re.sub(r'[\s{};/]+', '', prefixo)) >= 5:
            out[i] = prefixo
        elif prefixo:
            out[i] = ""
        # Se o próximo chunk começa com '{' ou lista de inicialização ': Base(...)',
        # garante que a assinatura esteja presente no início do próximo chunk
        if i + 1 < len(out):
            prox = out[i + 1].lstrip()
            if (prox.startswith('{') or prox.startswith(':')) and not prox.startswith(tail):
                out[i + 1] = f"{tail}\n{prox}"
    return [c for c in out if c.strip()]


def filter_cpp_example_chunk(chunk: str) -> tuple[bool, str]:
    """Avalia se um chunk de .cpp deve ser indexado em neopz_examples.
    Retorna (aprovado, classes_usadas_csv)."""
    if len(chunk.strip()) < 50:
        return False, ""

    if ("This file is part of the PZ environment" in chunk
            or "Universidade Estadual de Campinas" in chunk):
        if len(chunk.strip()) < 1000:
            return False, ""

    classes = find_tpz_classes_in_code(chunk) - {"TPZLogger"}
    tpz_classes = ", ".join(sorted(classes))

    sem_coment = remover_comentarios(chunk)
    linhas_uteis = [
        ln for ln in sem_coment.splitlines()
        if ln.strip()
        and not ln.strip().startswith('#include')
        and not ln.strip().startswith('#pragma')
    ]
    texto_util = '\n'.join(linhas_uteis).strip()

    # Descarta chunks que só contêm construtores/destrutores vazios ou chaves soltas
    sem_ctors_vazios = _CTOR_VAZIO_RE.sub('', texto_util)
    if len(re.sub(r'[\s{};]+', '', sem_ctors_vazios)) < 30:
        return False, ""

    if not classes and len(texto_util) < 150:
        return False, ""

    return True, tpz_classes



# ── Validação de MÉTODOS (não só classe/header) ─────────────────────────────────
#
# Até aqui, só o NOME da classe e do header eram validados — um método
# inventado numa classe real (ex: `gmesh->SetBoundaryTypeFancy(1)`, sendo
# TPZGeoMesh uma classe real) passava batido: a classe existe, o header
# existe, "✅ validado". Na prática, inventar um método de uma classe real é
# um jeito bem mais comum de alucinar do que inventar a classe inteira.
#
# Escolha de design: whitelist GLOBAL de métodos (não por classe). Fazer a
# checagem por classe exigiria inferir herança (o NeoPZ tem hierarquias
# profundas e com múltipla herança/templates) — arriscado demais de acertar só
# com regex, e um falso positivo aqui é pior que não checar nada (é
# literalmente o que já aconteceu com o bug do namespace: o guard-rail
# empurrando o modelo para longe do código certo). Uma whitelist global pega o
# caso mais danoso (método que não existe em NENHUM lugar do NeoPZ) sem correr
# esse risco.


def build_method_whitelist_from_chunks(chunks) -> set:
    """
    Deriva a whitelist global de métodos de ClassChunks já parseados — permite
    ao indexer parsear os .h UMA vez e derivar whitelist + índice do mesmo
    resultado, em vez de reparsear tudo para cada artefato.
    """
    methods = set()
    for chunk in chunks:
        for m in chunk.methods:
            if isinstance(m, dict):
                methods.add(m["name"])
            else:
                methods.add(m)
    return methods


def build_method_whitelist(base_path: Path) -> set:
    """
    Varre todos os .h e retorna o conjunto de nomes de método/função
    encontrados dentro de qualquer classe/struct/namespace (via
    extract_classes_from_header, que já lida com corpo completo, inline vs.
    declaração pura, etc). Usado pelo indexer para a whitelist de métodos.
    """
    methods = set()
    for h_file in base_path.rglob("*.h"):
        methods |= build_method_whitelist_from_chunks(extract_classes_from_header(h_file))
    return methods


def build_class_methods_index(base_path: Path) -> dict:
    """
    {classe: [metodos]} — mesma fonte de build_method_whitelist, mas SEM
    achatar tudo num set global.

    Por que isso existe além da whitelist global: para DETECTAR alucinação,
    global é mais seguro (ver nota acima). Mas para CORRIGIR automaticamente
    (reescrever o texto por um nome "parecido"), global é perigoso demais —
    a whitelist global tem ~3900 nomes curtos e genéricos (Create*, Get*,
    Set*, Add*...) repetidos de forma parecida em dezenas de classes
    diferentes. Isso já causou uma correção automática ERRADA de verdade:
    'TPZGeoMeshTools::CreateRectMesh' (inventado) virou
    'TPZGeoMeshTools::CreateMesh' (nome de OUTRA classe, por coincidência de
    string) em vez do método real 'CreateGeoMeshOnGrid'. Restringir a busca
    por correspondência aos métodos que aparecem REALMENTE naquela classe
    específica evita essa contaminação cruzada.

    Retorna apenas os métodos vistos diretamente na declaração da classe
    (não resolve herança) — por isso é usado só para tentar uma correção
    automática de alta confiança; se a classe não estiver aqui ou não houver
    candidato bom o bastante, a chamada some sem substituição, e continua
    marcada como suspeita para revisão/instrução no prompt.
    """
    chunks = [c for h_file in base_path.rglob("*.h")
              for c in extract_classes_from_header(h_file)]
    return build_class_methods_index_from_chunks(chunks)


# Declaração de herança: captura a lista de bases diretas (até o '{' ou ';').
# Ex: `class TPZF : public TPZA, private TPZB<T> {` → ("TPZF", "TPZA, private TPZB<T>")
_DECL_HERANCA_RE = re.compile(
    r'\bclass\s+(TPZ\w+)\s*(?:final\s*)?\s*:\s*'
    r'(?:public|private|protected)\s+([\w<>:,\s ]+)\{?')


def _split_bases(lista: str) -> list:
    """Divide a lista de bases na vírgula de nível zero — vírgulas DENTRO de
    `<...>` pertencem a argumentos de template (ex: `TPZMatBase<STATE,
    TPZMatSingleSpaceT<STATE>, TPZIsotropicPermeability>` é UMA base)."""
    partes, depth, inicio = [], 0, 0
    for i, c in enumerate(lista):
        if c == '<':
            depth += 1
        elif c == '>':
            depth = max(0, depth - 1)
        elif c == ',' and depth == 0:
            partes.append(lista[inicio:i])
            inicio = i + 1
    partes.append(lista[inicio:])
    return partes


def _resolver_nome_base(base: str) -> str:
    """Normaliza uma base da lista de herança: remove especificador de acesso
    (`public TPZA` → `TPZA`), parâmetros de template (`TPZFoo<T>` → `TPZFoo`)
    e qualificador de namespace (`NS::TPZFoo` → `TPZFoo`)."""
    base = re.sub(r'\b(?:public|private|protected|virtual)\b', '', base).strip()
    base = base.split('<', 1)[0].split('::')[-1].strip().rstrip('>').strip()
    return base


def _bases_com_interfaces(lista: str) -> list:
    """Bases diretas de uma lista de herança MAIS os nomes TPZ* dos seus
    argumentos de template. O NeoPZ injeta interfaces pela pack
    `Interfaces...` de TPZMatBase: `class TPZMixedDarcyFlow : public
    TPZMatBase<STATE, ..., TPZIsotropicPermeability>` herda
    SetConstantPermeability por esse caminho, invisível para o grafo de
    bases (idem TPZMatWithMem → SetDefaultMem/SetUpdateMem). Erra para o
    permissivo, que é o lado seguro aqui."""
    bases = [b for b in (_resolver_nome_base(b) for b in _split_bases(lista or "")) if b]
    for base_crua in _split_bases(lista or ""):
        nome = _resolver_nome_base(base_crua)
        for extra in re.findall(r'TPZ\w+', base_crua):
            if extra != nome and extra not in bases:
                bases.append(extra)
    return bases


def build_inheritance_index(base_path: Path) -> dict:
    """
    Varre os .h e retorna {classe: [bases diretas]} — o grafo de herança do
    NeoPZ. Só registra arestas DIRETAS: a resolução transitiva (ancestrais de
    ancestrais) é feita na consulta, via BFS em _metodo_na_hierarquia — assim
    o índice fica fiel ao que está declarado nos headers, sem duplicar arestas.
    """
    indice = {}
    for h_file in base_path.rglob("*.h"):
        try:
            content = h_file.read_text(encoding='utf-8', errors='replace')
        except Exception:
            continue
        for m in _DECL_HERANCA_RE.finditer(content):
            cls, lista = m.group(1), m.group(2)
            bases = _bases_com_interfaces(lista)
            if bases:
                existentes = indice.setdefault(cls, [])
                for b in bases:
                    if b not in existentes:
                        existentes.append(b)
    return indice


def build_class_methods_index_from_chunks(chunks) -> dict:
    """Versão de build_class_methods_index para ClassChunks já parseados
    (mesma motivação de build_method_whitelist_from_chunks)."""
    index: dict = {}
    for chunk in chunks:
        if not chunk.methods:
            continue
        existentes = index.setdefault(chunk.class_name, {})
        for m in chunk.methods:
            if isinstance(m, str):
                continue
            name = m["name"]
            if name in existentes:
                existentes[name]["min_args"] = min(existentes[name]["min_args"], m["min_args"])
                existentes[name]["max_args"] = max(existentes[name]["max_args"], m["max_args"])
                sigs = existentes[name].setdefault("sigs", [])
                for s in m.get("sigs", []):
                    if s not in sigs and len(sigs) < 6:
                        sigs.append(s)
            else:
                existentes[name] = {"min_args": m["min_args"], "max_args": m["max_args"],
                                    "sigs": list(m.get("sigs", []))}
    return index


# Vincula variável -> classe TPZ, para restringir a checagem de método a
# chamadas em objetos que a gente tem confiança razoável de que são de fato
# instâncias TPZ (evita marcar chamadas de STL/C++ padrão como suspeitas,
# ex: vetor.push_back(), que nunca estariam numa whitelist do NeoPZ).
_BIND_AUTOPOINTER_RE = re.compile(r'\bTPZAutoPointer\s*<\s*(TPZ\w+)\s*>\s*[\*&]?\s*(\w+)\b')
_BIND_POINTER_REF_RE = re.compile(r'\b(TPZ\w+)\s*[\*&]\s*(\w+)\s*(?:[=;]|\()')
_BIND_STACK_VALUE_RE = re.compile(r'\b(TPZ\w+)\s+(\w+)\s*\(')
# Declaração "nua" com construtor padrão, sem parênteses nem args (ex:
# `TPZGeoMesh mesh;`) — faltava esse caso: sem ele, uma variável declarada
# assim nunca é vinculada a nenhuma classe, e QUALQUER método chamado nela
# (real ou inventado) passa batido pela validação, sem nenhum aviso. Já
# aconteceu de verdade: `mesh.SetType(...)`, `mesh.AddVertex(...)`,
# `mesh.GenerateMesh()` (tudo inventado) não foram sinalizados por causa
# desse buraco.
_BIND_BARE_VALUE_RE = re.compile(r'\b(TPZ\w+)\s+(\w+)\s*;')
_BIND_AUTO_NEW_RE = re.compile(r'\bauto\s*[\*&]?\s*(\w+)\s*=\s*new\s+(TPZ\w+)\s*[\(<]')

_METHOD_CALL_RE = re.compile(r'\b(\w+)\s*(?:->|\.)\s*([A-Za-z_]\w*)\s*\(')
_QUALIFIED_CALL_RE = re.compile(r'\b(TPZ\w+)::([A-Za-z_]\w*)\s*\(')

# Chamadas de CONSTRUTOR: `new TPZFoo(...)` e declaração em stack
# `TPZFoo<...> var(...)`. Construtores ficam no class_methods_index sob o
# próprio nome da classe (ex: index["TPZManVector"]["TPZManVector"]) — caso
# real do benchmark: `TPZManVector<REAL,3> v(1., 2., 3.)` compilava só para
# o g++ recusar com "no matching function", erro que a checagem por índice
# pega antes de gastar uma tentativa.
_CTOR_NEW_RE   = re.compile(r'\bnew\s+(TPZ\w+)\s*(?:<[^;{}()]*>)?\s*\(')
# ':' liberado de propósito no lookbehind: a declaração qualificada
# `pzgeom::TPZGeoQuad q(...)` — que o próprio pipeline passa a escrever via
# correção de namespaces — também é chamada de construtor e deve ser checada.
_CTOR_STACK_RE = re.compile(r'(?<![\w.>])(TPZ\w+)\s*(?:<[^;{}()]*>)?\s+(\w+)\s*\(')
# Depois do ')' de `TPZFoo NomeDaFuncao(...) {` vem '{' (opcionalmente com
# 'const'): é definição de função que retorna a classe por valor, não
# construção de variável — não pode ser checada contra a aridade do ctor.
_CTOR_TAIL_DEF_RE = re.compile(r'\s*(?:const\s*)?\{')


def _bind_variables_to_classes(code: str) -> dict:
    """
    Heurística leve para inferir {nome_da_variavel: [ClasseTPZ, ...]} a partir
    de declarações no próprio trecho de código gerado. Não é um parser de C++
    completo (não resolve typedefs locais, não segue reatribuições nem
    escopos) — é suficiente para os padrões de código NeoPZ mais comuns (ver
    reference_solutions/task_03_poisson2d/poisson.cpp).

    O mesmo nome pode ser ligado a classes diferentes em funções diferentes
    (ex: `cmesh` como TPZCompMesh numa função e TPZMultiphysicsCompMesh em
    outra no esqueleto modular) — por isso o valor é uma lista e quem checa
    decide como tratar a ambiguidade.
    """
    bindings = {}

    def _bind(var: str, cls: str) -> None:
        classes = bindings.setdefault(var, [])
        if cls not in classes:
            classes.append(cls)

    # ordem: dos mais específicos para os mais genéricos, para que um bind
    # mais específico não seja sobrescrito por um genérico depois
    for regex in (_BIND_AUTO_NEW_RE,):
        for var, cls in regex.findall(code):
            _bind(var, cls)
    for regex in (_BIND_AUTOPOINTER_RE, _BIND_POINTER_REF_RE, _BIND_STACK_VALUE_RE, _BIND_BARE_VALUE_RE):
        for cls, var in regex.findall(code):
            _bind(var, cls)
    return bindings


def _enclosing_function_body(code: str, pos: int):
    """Retorna o cabeçalho + corpo `{ ... }` do bloco de nível topo que contém
    `pos`, ou None se `pos` estiver fora de qualquer bloco."""
    i = 0
    n = len(code)
    in_line_comment = False
    in_block_comment = False
    in_string = False
    inicio_decl = 0

    while i < n:
        c = code[i]
        nc = code[i + 1] if i + 1 < n else ''
        if in_line_comment:
            if c == '\n':
                in_line_comment = False
        elif in_block_comment:
            if c == '*' and nc == '/':
                in_block_comment = False
                i += 1
        elif in_string:
            if c == '"' and (i == 0 or code[i - 1] != '\\'):
                in_string = False
        elif c == '/' and nc == '/':
            in_line_comment = True
        elif c == '/' and nc == '*':
            in_block_comment = True
        elif c == '"':
            in_string = True
        elif c == ';':
            inicio_decl = i + 1
        elif c == '{':
            if i > pos:
                return None
            fecha = _find_matching_brace(code, i)
            if i <= pos <= fecha:
                return code[inicio_decl:fecha + 1]
            i = fecha
            inicio_decl = fecha + 1
        i += 1
    return None


def _count_call_args(code: str, open_pos: int):
    """Conta os argumentos de uma chamada de método a partir da posição do '('.
    Retorna None quando a chamada usa reticências ilustrativas (`...`)."""
    close_pos = _scan_matching_paren(code, open_pos)
    if close_pos == -1:
        return 0
    args_str = code[open_pos + 1:close_pos].strip()
    if not args_str:
        return 0
    if "..." in args_str:
        return None
    
    depth = 0
    commas = 0
    i = 0
    n = len(args_str)
    
    while i < n:
        c = args_str[i]
        if c == '-' and args_str.startswith('->', i):
            i += 2  # `mat->CreateBC(...)`: a seta não fecha um `<`
            continue
        if c in '<([{':
            depth += 1
        elif c in '>)]}':
            depth = max(0, depth - 1)
        elif c == ',' and depth == 0:
            commas += 1
        i += 1
        
    return commas + 1


_MAX_NIVEIS_HERANCA = 5


def _metodo_na_hierarquia(cls: str, metodo: str, class_methods_index: dict,
                          inheritance_index: dict,
                          max_niveis: int = _MAX_NIVEIS_HERANCA) -> bool:
    """BFS sobre inheritance_index: True se `metodo` está declarado em `cls`
    ou em algum ancestral (direto ou transitivo, até `max_niveis` níveis).

    É o que fecha o buraco da whitelist global: `an.SetForcingFunction(...)`
    num TPZLinearAnalysis passava porque SetForcingFunction existe no NeoPZ —
    mas na classe ERRADA (TPZAnalysis → não, TPZLinearAnalysis herda de
    TPZAnalysis? se sim, é válido; se o método só existe em outra árvore, é
    suspeito)."""
    visitados = {cls}
    fila = [cls]
    nivel = 0
    while fila and nivel <= max_niveis:
        proximo_nivel = []
        for c in fila:
            metodos = class_methods_index.get(c)
            if metodos and metodo in metodos:
                return True
            for base in inheritance_index.get(c, []):
                if base not in visitados:
                    visitados.add(base)
                    proximo_nivel.append(base)
        fila = proximo_nivel
        nivel += 1
    return False


def _msg_erro_aridade(cls: str, method: str, entrada: dict, call_args: int) -> str:
    """Monta a msg de erro de aridade. Se o índice tiver `sigs` (assinaturas
    verbatim do header), anexa — o modelo precisa ver a assinatura real para
    corrigir a chamada no retry. Índices antigos sem `sigs` produzem a msg
    exatamente como antes."""
    min_args, max_args = entrada["min_args"], entrada["max_args"]
    if min_args == max_args:
        msg = f"{cls}::{method} expects exactly {min_args} argument(s), but got {call_args}."
    else:
        msg = f"{cls}::{method} expects between {min_args} and {max_args} arguments, but got {call_args}."
    sigs = entrada.get("sigs", [])
    if len(sigs) == 1:
        msg += f" Signature: {sigs[0]}"
    elif sigs:
        msg += f" Signatures: {' | '.join(sigs[:3])}"
    return msg


def _checar_construtores(code: str, class_whitelist: set, class_methods_index: dict,
                         suspeitos_aridade: list) -> None:
    """Checa a aridade de chamadas de construtor (`new TPZFoo(...)` e
    `TPZFoo var(...)`) contra a entrada do próprio nome da classe no
    class_methods_index. Acrescenta mensagens a `suspeitos_aridade`."""
    if not class_methods_index:
        return

    def _checar_ctor(cls: str, open_pos: int):
        if cls not in class_whitelist:
            return  # classe desconhecida — isso é alucinação de classe
        entrada = class_methods_index.get(cls, {}).get(cls)
        if entrada is None:
            return  # sem construtor declarado no índice — nada a comparar
        call_args = _count_call_args(code, open_pos)
        if call_args is None:
            return
        if call_args < entrada["min_args"] or call_args > entrada["max_args"]:
            msg = _msg_erro_aridade(cls, cls, entrada, call_args)
            if msg not in suspeitos_aridade:
                suspeitos_aridade.append(msg)

    for m in _CTOR_NEW_RE.finditer(code):
        _checar_ctor(m.group(1), m.end() - 1)

    for m in _CTOR_STACK_RE.finditer(code):
        cls, var = m.group(1), m.group(2)
        open_pos = m.end() - 1
        if var == "main":
            continue
        close_pos = _scan_matching_paren(code, open_pos)
        if close_pos == -1:
            continue
        if _CTOR_TAIL_DEF_RE.match(code, close_pos + 1):
            continue  # definição de função retornando a classe, não um ctor
        _checar_ctor(cls, open_pos)


def find_suspicious_method_calls(code: str, method_whitelist: set, class_whitelist: set = None, class_methods_index: dict = None, inheritance_index: dict = None) -> tuple[list, list]:
    """
    Retorna uma lista de (variavel_ou_classe, metodo) para chamadas de método
    que:
      (a) foram feitas em uma variável que a heurística conseguiu associar com
          confiança a uma classe TPZ (ex: `gmesh->Foo()` onde `gmesh` foi
          declarado como `TPZAutoPointer<TPZGeoMesh> gmesh = ...`), OU
      (b) são chamadas qualificadas explícitas `TPZAlgumaCoisa::Foo(...)`;
    e cujo nome de método NÃO aparece na whitelist global de métodos.

    Chamadas em variáveis de tipo desconhecido (int, std::vector, ponteiro
    genérico, etc) são ignoradas de propósito — não dá pra saber se são
    métodos do NeoPZ ou de outra coisa, e marcar isso geraria falso positivo
    (ex: vetor.push_back(x) não é NeoPZ, não deveria ser sinalizado).
    """
    if not method_whitelist:
        return [], []

    class_whitelist = class_whitelist or set()
    bindings = _bind_variables_to_classes(code)

    suspeitos_nome = []
    suspeitos_aridade = []
    seen_nome = set()

    def _checar(cls: str, method: str, open_pos: int):
        """Devolve ("nome", (cls, method)) ou ("aridade", msg) se a chamada
        seria suspeita para `cls`, ou None se ela é legítima."""
        if method not in method_whitelist:
            return ("nome", (cls, method))
        metodos_classe = class_methods_index.get(cls) if class_methods_index else None
        if metodos_classe is None:
            return None  # sem índice por classe → comportamento antigo (whitelist global basta)
        if method not in metodos_classe:
            # O método existe no NeoPZ (whitelist global) mas NÃO nesta classe.
            # Só é legítimo se vier de um ancestral — `an.SetForcingFunction`
            # num TPZLinearAnalysis é válido porque herdado; na classe errada
            # é alucinação que antes passava batida. Sem inheritance_index,
            # mantém o comportamento antigo (não sinaliza).
            if (inheritance_index
                    and not _metodo_na_hierarquia(cls, method, class_methods_index,
                                                  inheritance_index)):
                return ("nome", (cls, method))
            return None
        entrada = metodos_classe[method]
        call_args = _count_call_args(code, open_pos)
        if call_args is None:
            return
        if call_args < entrada["min_args"] or call_args > entrada["max_args"]:
            return ("aridade", _msg_erro_aridade(cls, method, entrada, call_args))
        return None

    def _registrar(resultado) -> None:
        if resultado is None:
            return
        tipo, valor = resultado
        if tipo == "nome":
            if valor not in seen_nome:
                seen_nome.add(valor)
                suspeitos_nome.append(valor)
        elif valor not in suspeitos_aridade:
            suspeitos_aridade.append(valor)

    for m in _METHOD_CALL_RE.finditer(code):
        var, method = m.group(1), m.group(2)
        open_pos = m.end() - 1
        classes = bindings.get(var)
        if not classes:
            continue
        # construtor/destrutor explícito (ex: `gmesh->~TPZGeoMesh()`, raro mas
        # válido) ou chamada cujo "método" é na verdade o nome da classe
        if any(method in (cls, f"~{cls}") for cls in classes):
            continue
        if len(classes) > 1:
            corpo_local = _enclosing_function_body(code, m.start())
            if corpo_local:
                locais = _bind_variables_to_classes(corpo_local).get(var)
                if locais:
                    classes = locais
        if len(classes) == 1:
            _registrar(_checar(classes[0], method, open_pos))
            continue
        # Variável ambígua (mesmo nome ligado a classes diferentes em funções
        # diferentes): só sinaliza se a chamada falhar para TODOS os
        # candidatos — aceita por um deles já basta para absolver.
        resultados = [_checar(cls, method, open_pos) for cls in classes]
        if all(r is not None for r in resultados):
            _registrar(resultados[0])

    for m in _QUALIFIED_CALL_RE.finditer(code):
        cls = m.group(1)
        method = m.group(2)
        open_pos = m.end() - 1
        if cls not in class_whitelist:
            continue  # classe já é desconhecida — isso é alucinação de classe, não de método
        if method in (cls, f"~{cls}"):
            continue
        _registrar(_checar(cls, method, open_pos))

    _checar_construtores(code, class_whitelist, class_methods_index,
                         suspeitos_aridade)

    return suspeitos_nome, suspeitos_aridade
