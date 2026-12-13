"""Suposicoes explicitas em programas de simulacao.

O professor notou um pedido de simulacao de Darcy respondido com valores
inventados em silencio. Quando a pergunta pede uma simulacao fisica sem dar
os dados (dominio, coeficientes, fonte, contorno), o prompt ganha uma
instrucao: valores padrao, secao "Assumptions" no comeco, constantes
nomeadas e uma pergunta curta no fim.

A instrucao entra so nessas perguntas (decididas aqui, de forma
deterministica). No prompt fixo o modelo Fast a aplicava em todo programa
completo, ate nos de tecnica (Gmsh, Eigen, refinamento) e nos que ja traziam
os valores. A checagem final so avisa (log e eval), sem forcar retry.
"""
import re

INSTRUCAO_SUPOSICOES = """
MISSING PHYSICAL DATA: this question asks for a simulation but does not give the domain, the coefficients, the source term or the boundary conditions. Write the complete program with reasonable default values and make every assumption visible:
  (a) start the answer with a short "**Assumptions**" list: one line per assumed value and what it means physically (e.g. "K = 1: homogeneous, isotropic permeability");
  (b) declare those values once, as named constants in one block right after the material-id enum (e.g. `constexpr REAL permeability{1.};`, `constexpr REAL pressureLeft{1.};`): domain size, number of divisions, polynomial order p, coefficients, source, and the type and value of the condition on each boundary named bottom/right/top/left; the functions use these names, never a bare number for a physical value;
  (c) end with one short question listing the data the user should send to adapt the program to their problem.
If you answer with theory or a short snippet instead of a complete program, ignore this rule.
"""

# Numeros que nao sao dados fisicos: 2D/3D, H1, L2, H(div), C++17, p=2...
_NAO_DADO_RE = re.compile(r"(?i)\b[123]\s*-?d\b|\bh\s*\(?\s*(?:div|curl)\s*\)?|\bh1\b|\bl2\b|c\+\+\s*\d+|\bp\s*=\s*\d\b")
# Pedido de um problema fisico (pt/en)
_FISICO_RE = re.compile(
    r"(?i)darcy|\bflow\b|fluxo|escoamento|\bbeam\b|\bviga|cantilever|engastad|elastic|"
    r"\bheat|calor|temperat|thermal|t[eé]rmic|poisson|laplace|diffusion|difus|porous|poros|"
    r"pressure|press[aã]o|\bplate\b|\bplaca|deforma|stress|tens[aã]o|simulat|simula")
# Programa sobre uma tecnica: o problema fisico e so caso de teste
_TECNICA_RE = re.compile(
    r"(?i)gmsh|json|eigen|lapack|metis|pardiso|mumps|\bmkl\b|pyvista|\.vtk|refin|convergen|"
    r"refpattern|material\s+(?:pr[oó]prio|customizado)|(?:own|custom|my)\s+\w*\s*material|"
    r"deriv|newton|time\s*step|passo\s+de\s+tempo|nonlinear|n[aã]o[\s-]linear|eigenvalue|"
    r"autovalor|snippet|trecho|excerpt|benchmark|timer|thread|paralel|parallel|"
    r"precondi|iterativ|\bcg\b|gmres|condens|hybrid|h[ií]brid|lagrange|projec|proje[cç]")
# Pede codigo (programa/simulacao), nao so uma explicacao
_PEDE_CODIGO_RE = re.compile(
    r"(?i)program|c[oó]digo|\bcode\b|simulat|simula|escrev|\bwrite\b|\bfa[zcç]a?\b|"
    r"implement|\bsolve\b|resolv|calcul|comput")
_MAIN_RE = re.compile(r"\bint\s+main\s*\(")
_SIMULACAO_RE = re.compile(
    r"\bTPZ(?:MatPoisson|DarcyFlow|MixedDarcyFlow|Elasticity2D|Elasticity3D|"
    r"MatLaplacian|HybridDarcyFlow|Wave\w*|Heat\w*|MatHelmholtz\w*)\b"
    r"|public\s+TPZMatBase\s*<")
_SECAO_RE = re.compile(
    r"(?im)^\s*(?:#{1,4}\s*|\*\*|-\s*\*\*)?\s*(?:assumptions?|assumed values|suposi[cç](?:ao|ão|oes|ões))\b")


def pergunta_traz_dados(pergunta: str) -> bool:
    """A pergunta da algum valor numerico do problema (dominio, K, E, contorno...)?"""
    return bool(re.search(r"\d", _NAO_DADO_RE.sub(" ", pergunta)))


def pedir_suposicoes(pergunta: str) -> bool:
    """Pedido de simulacao fisica, sem dados e sem ser sobre uma tecnica."""
    return bool(_FISICO_RE.search(pergunta)
                and _PEDE_CODIGO_RE.search(pergunta)
                and not _TECNICA_RE.search(pergunta)
                and not pergunta_traz_dados(pergunta))


def instrucao_para(pergunta: str) -> str:
    return INSTRUCAO_SUPOSICOES if pedir_suposicoes(pergunta) else ""


def e_programa_de_simulacao(resposta: str) -> bool:
    return bool(_MAIN_RE.search(resposta) and _SIMULACAO_RE.search(resposta))


def tem_secao_suposicoes(resposta: str) -> bool:
    """Ha uma secao de suposicoes antes do primeiro bloco de codigo?"""
    return bool(_SECAO_RE.search(resposta.split("```", 1)[0]))


def faltam_suposicoes(pergunta: str, resposta: str) -> bool:
    """Pedido vago de simulacao respondido com programa, mas sem a secao."""
    return (pedir_suposicoes(pergunta)
            and e_programa_de_simulacao(resposta)
            and not tem_secao_suposicoes(resposta))


def perguntou_demais(pergunta: str, resposta: str) -> bool:
    """A pergunta nao pedia a secao (trouxe os dados ou e sobre tecnica), mas ela veio."""
    return not pedir_suposicoes(pergunta) and tem_secao_suposicoes(resposta)
