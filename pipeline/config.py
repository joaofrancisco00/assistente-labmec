from pathlib import Path

try:
    from langchain_google_genai import ChatGoogleGenerativeAI
except ImportError:
    ChatGoogleGenerativeAI = None

try:
    from langchain_openai import ChatOpenAI
except ImportError:
    ChatOpenAI = None

try:
    from langchain_ollama import ChatOllama
except ImportError:
    try:
        from langchain_community.chat_models import ChatOllama
    except ImportError:
        ChatOllama = None

try:
    from langchain_ollama import OllamaLLM
except ImportError:
    try:
        from langchain_community.llms import Ollama as OllamaLLM
    except ImportError:
        OllamaLLM = None

try:
    from langchain_huggingface import HuggingFaceEmbeddings as _HuggingFaceEmbeddings
except ImportError:
    try:
        from langchain_community.embeddings import HuggingFaceEmbeddings as _HuggingFaceEmbeddings
    except ImportError:
        _HuggingFaceEmbeddings = None

_embeddings_cache = {}
_global_embeddings = None

class _CachedEmbeddings:
    def __init__(self, base_embeddings):
        self.base_embeddings = base_embeddings

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self.base_embeddings.embed_documents(texts)

    def embed_query(self, text: str) -> list[float]:
        if text not in _embeddings_cache:
            _embeddings_cache[text] = self.base_embeddings.embed_query(text)
        return _embeddings_cache[text]

def HuggingFaceEmbeddings(*args, **kwargs):
    global _global_embeddings
    if _global_embeddings is None:
        base = _HuggingFaceEmbeddings(*args, **kwargs)
        _global_embeddings = _CachedEmbeddings(base)
    return _global_embeddings

try:
    from langchain_chroma import Chroma
except ImportError:
    try:
        from langchain_community.vectorstores import Chroma
    except ImportError:
        Chroma = None

# ── Configurações ──────────────────────────────────────────────────────────────
NVIDIA_BASE_URL        = "https://integrate.api.nvidia.com/v1"
NVIDIA_MODEL           = "nvidia/nemotron-3.5-super-vl-120b-a12b"
# Opção "precisa" do app: na comparação da reserva (evals/curadoria/comparacao_modelos.md)
# o Kimi tirou 4.89 contra ~3.85 do nemotron, mas com mediana de 212 s por resposta.
NVIDIA_MODEL_PRECISO   = __import__("os").environ.get("NVIDIA_MODEL_PRECISO", "moonshotai/kimi-k3.1-pro")
GEMINI_MODEL           = "gemini-3.6-flash"
OLLAMA_MODEL           = "qwen2.5-coder:7b"

NUM_CTX                = 16384

EMBED_MODEL            = "BAAI/bge-base-en-v1.5"
RERANKER_MODEL         = "cross-encoder/ms-marco-MiniLM-L-6-v2"

INDEX_DIR              = Path("./banco_chroma_develop")
WHITELIST_FILE         = INDEX_DIR / "whitelist.txt"
HEADERS_WHITELIST_FILE = INDEX_DIR / "headers_whitelist.txt"
METHODS_WHITELIST_FILE = INDEX_DIR / "methods_whitelist.txt"
CLASS_METHODS_INDEX_FILE = INDEX_DIR / "class_methods_index.json"
ENUM_VALUES_INDEX_FILE = INDEX_DIR / "enum_values_index.json"
INHERITANCE_INDEX_FILE = INDEX_DIR / "inheritance_index.json"
CLASS_NAMESPACE_INDEX_FILE = INDEX_DIR / "class_namespace_index.json"

HEADER_INDEX_DIR        = Path("./header_index")
CLASS_HEADER_INDEX_FILE  = HEADER_INDEX_DIR / "class_header_index.json"
COLLISIONS_FILE          = HEADER_INDEX_DIR / "collisions.json"

LEGACY_CLASSES_FILE     = INDEX_DIR / "legacy_classes.txt"

LOG_INTERACOES_FILE     = Path("./logs/interacoes.jsonl")
LLM_CACHE_FILE          = Path("./.cache/llm_cache.sqlite")

RENAMES_FILE            = Path("./renames.json")
TEMPERATURE            = 0.1
MAX_RETRIES            = 2
# Rodada 7: tentativas com thinking levaram ate 18 min e acabaram em resposta
# vazia ou pior. Passado este limite a tentativa e abandonada e fica a melhor.
THINKING_LIMITE_S      = float(__import__("os").environ.get("THINKING_LIMITE_S", "120"))
# Retry com o modelo preciso (Kimi) quando a 1a tentativa do Fast falha na
# validacao. Desligado por padrao (RETRY_PRECISO=1 liga); o Kimi leva minutos.
RETRY_PRECISO_LIMITE_S = float(__import__("os").environ.get("RETRY_PRECISO_LIMITE_S", "480"))
# Teto de tokens gerados por chamada. A maior resposta normal do eval tem ~13
# mil caracteres (~3,5 mil tokens); o teto e folgado para caber o raciocinio do
# thinking e so existe para cortar uma saida degenerada (rodada 8: 400 KB de
# #include repetidos). O detector de repeticao costuma cortar bem antes.
MAX_TOKENS_RESPOSTA    = int(__import__("os").environ.get("MAX_TOKENS_RESPOSTA", "24000"))
K_HEADERS              = 4
K_EXAMPLES             = 4
EXAMPLE_POOL_MULT      = 6

COL_HEADERS  = "neopz_headers"
COL_EXAMPLES = "neopz_examples"
COL_WIKI     = "neopz_wiki"

K_WIKI       = 3
K_WIKI_CONCEITOS = 1

# Score mínimo do reranker por coleção (defaults conservadores; calibrar via benchmark)
RERANK_MIN_HEADERS  = -2.0
RERANK_MIN_EXAMPLES = 1.0
RERANK_MIN_WIKI     = -5.0
RERANK_STRONG_RECIPE = 3.5
HYBRID_RECIPE_MIN_SCORE = 3.0
# Pergunta teórica / trecho curto: a melhor receita só entra com rerank alto
# (eval com LLM: receita certa em 1º lugar com +6.3/+4.2/+2.9 era cortada)
RECEITA_EXPLICATIVA_MIN = 2.5
# Classe citada pelo nome que aparece em no máximo N receitas puxa a melhor
# delas para o contexto (a receita é a única fonte com o fluxo de uso).
RECEITA_CLASSE_RARA_MAX = 2

INCLUDES_LIXO_CONHECIDOS = {"neopz.h", "pz.h", "pzc.h"}

# Mapa intenção→classes: palavras-chave (regex \b...\b, case-insensitive) na
# pergunta sugerem classes NeoPZ mesmo quando o usuário não cita o nome —
# alimenta os `garantidos`, o boost e os cards da wiki em _recuperar_contexto.
MAPA_INTENCAO_CLASSE = {
    r"vtk|paraview|definegraphmesh": ["TPZVTKGenerator", "TPZLinearAnalysis"],
    r"gmres|bicgstab|jacobi|\bssor\b|conjugate\s+gradient": ["TPZStepSolver"],
    r"(?:geometric.*mesh|malha.*geom[ée]trica|tpzgeomesh|gmesh).*(?:vtk|paraview)|(?:vtk|paraview).*(?:geometric|malha.*geom[ée]trica|tpzgeomesh|gmesh)|printgmeshvtk|export.*geomesh": [
        "TPZVTKGeoMesh",
    ],
    r"refine|refinement|refin": ["TPZCheckGeom", "TPZGenSpecialGrid", "TPZGeoEl"],
    r"condens|schur":           ["TPZCompMeshTools", "TPZCondensedCompEl", "TPZMatRed"],
    r"elastic|elasticity|elast|cantilever|\bbeam\b|\bviga\b|engastad|young'?s?\s+modul|m[oó]dulo\s+de\s+young|poisson'?s?\s+ratio|coeficiente\s+de\s+poisson|plane\s+stress|plane\s+strain": ["TPZElasticity2D", "TPZElasticity3D"],
    r"neumann":                 ["TPZMatLoadCasesBC"],
    r"gmsh|\.msh\b":            ["TPZGmshReader"],
    r"gengrid|structured grid": ["TPZGenGrid2D"],
    r"h\(div\)|hdiv":           ["TPZCompMesh", "TPZNullMaterial", "TPZCompElHDiv"],
    r"approx.*creator|hdiv.*creator": ["TPZHDivApproxCreator"],
    r"h1.*creator|tpzh1approxcreator": ["TPZH1ApproxCreator", "TPZApproxCreator"],
    r"\bh1\b.*darcy|darcy.*\bh1\b": ["TPZDarcyFlow"],
    r"mixed.*darcy|darcy.*mixed|darcy.*misto|misto.*darcy": ["TPZMixedDarcyFlow", "TPZHDivApproxCreator"],
    r"adds?\b.*\bnodes?\b|create.*node|manual.*mesh|mesh.*manual": [
        "TPZGeoMesh", "TPZGeoNode", "TPZManVector",
    ],
    r"(?<!de )poisson(?!'?s?\s+ratio)|laplac": ["TPZMatPoisson", "TPZGeoMeshTools"],
    r"thread|paralel|parallel|multithread": ["TPZSkylineStructMatrix"],
    r"robin|convec\w* (?:boundary|condition)|condutivid|conductivit|permeabilid|permeabilit": ["TPZDarcyFlow"],
    r"complex|complexo|helmholtz|\bcstate\b": ["TPZMatPoisson", "TPZCompMesh"],
    r"(?:error|erro)\w* (?:of|per|por|de) (?:each |cada )?element|element-?wise error|erro por elemento": ["TPZCompMesh"],
    r"\bintegra\w*\b.{0,40}\b(?:solu|domain|dom[ií]nio|field|campo)|\bintegral\b": ["TPZCompMesh"],
    r"\b(?:area|[áa]rea|volume|length|comprimento|measure|medida)\b.{0,40}\b(?:element|elemento)|\b(?:element|elemento)\w*\b.{0,40}\b(?:area|[áa]rea|volume)\b": ["TPZGeoEl"],
    # Conducao de calor estacionaria e o Poisson do NeoPZ (nao ha material termico)
    r"\bheat\b(?!\.)|heated|temperatur|thermal|t[eé]rmic|calor|aquecid": ["TPZMatPoisson", "TPZGeoMeshTools"],
    r"h\(?curl\)?|curl": ["TPZCompElHCurl", "TPZHCurlProjection", "TPZCompMesh"],
    r"l2.*error|exact.*sol|evaluate.*error|postprocesserror|erro.*l2|solu[çc][ãa]o.*exata": [
        "TPZLinearAnalysis", "TPZAnalysis", "TPZMatErrorSingleSpace", "TPZMatPoisson",
    ],
    r"p[- ]?refin|polynomial.*order|ordem.*polinomial|setdefaultorder|prefine": [
        "TPZInterpolationSpace", "TPZCompEl", "TPZCompMesh",
    ],
    r"dirichlet|robin|boundary.*condition|condi[çc][ãa]o.*contorno|forcingfunctionbc": [
        "TPZBndCondT", "TPZBndCond",
    ],
    r"equation.?filter|active.?equation|tpzequationfilter": [
        "TPZEquationFilter", "TPZSkylineStructMatrix", "TPZStructMatrix",
    ],
    r"custom.*material|material.*custom|tpzmatbase|\bcontribute\b": [
        "TPZMatBase", "TPZMaterialDataT", "TPZMaterialData",
    ],
    r"neighbou?r|vizinho|geoelside": ["TPZGeoElSide", "TPZGeoEl"],
    # Integrações com bibliotecas externas (receitas task_16..19)
    r"gmsh\s*(?:c\+\+\s*)?api|<gmsh\.h>|gmsh::model|physical\s+group": ["TPZGmshReader"],
    # TPZEigenAnalysis fica de fora: no contexto ele puxa o modelo para
    # an.EigenSolver(), e o problema generalizado com TPZMatPoisson não passa
    # por ele (rodadas 1-4 do autovalores_lapack)
    r"eigenval|eigenvec|autovalor|autovetor|\blapack\b": [
        "TPZLapackEigenSolver", "TPZFStructMatrix", "TPZLinearAnalysis",
    ],
    r"\bmetis\b|\bemetis\b|renumber|renumera": ["TPZLinearAnalysis", "TPZAnalysis"],
    r"\bmumps\b|pardiso|\bmkl\b": ["TPZSSpStructMatrix", "TPZSkylineStructMatrix"],
    r"\beigen\s*3\b|\beigen::|<eigen/|eigen\s+matri|matrixxd": ["TPZFMatrix", "TPZFStructMatrix"],
    # Eigen como opção de build do NeoPZ (USING_EIGEN): a classe que usa a
    # biblioteca é TPZEigenSparseMatrix; sem isto o nome puxava as classes
    # de autovalor (TPZEigenAnalysis), que não têm relação com o Eigen3
    r"using_eigen|eigen\s+library|(?:integrat\w*|use|uses|with)\s+(?:the\s+)?eigen\b": [
        "TPZEigenSparseMatrix", "TPZSSpStructMatrix",
    ],
    # Padrões dos projetos LabMeC (receitas task_20..23 e code/utilities.md)
    r"tpzmatcombinedspaces|combined[\s-]*spaces?|multiphysic\w*\s+material|material\s+multif[íi]sico|\bdatavec\b": [
        "TPZMatCombinedSpacesT", "TPZMatBase", "TPZMultiphysicsCompMesh", "TPZMixedDarcyFlow",
    ],
    r"newton|non-?linear|n[ãa]o[- ]linear|time[\s-]*step|transient|transiente|implicit\s+euler|tpzmatwithmem|setupdatemem": [
        "TPZMatWithMem", "TPZLinearAnalysis", "TPZSkylineNSymStructMatrix",
    ],
    r"(?:h[\s-]*|mesh\s+)?convergence\s+(?:study|rates?|tests?|order|analysis)|estudo\s+de\s+converg[êe]ncia|error\s+rates?|taxas?\s+de\s+(?:erro|converg)|tlaplaceexample|analytic\s+solution|tpzanalyticsolution|manufactured": [
        "TLaplaceExample1", "TPZAnalyticSolution", "TPZLinearAnalysis",
    ],
    r"grefdbase|refpattern|ref(?:inement)?\s+pattern|hanging\s+nodes?|n[óo]s?\s+pendentes|local\w*\s+refin|refin\w*\s+local|adaptiv": [
        "TPZRefPatternDataBase", "TPZRefPatternTools", "TPZGeoEl",
    ],
    r"tpzfnmatrix|tpzmanvector|tpzlogger|\bpz_log\b|log4cxx|logpz_|tpzsimpletimer|\btimer\b|cron[ôo]metro": [
        "TPZFNMatrix", "TPZLogger", "TPZSimpleTimer",
    ],
}

# Problema fisico descrito sem o nome da equacao: a busca (embedding e rerank)
# nao liga "placa aquecida" a "Poisson" e descarta todas as receitas. A
# expansao entra so na consulta de busca, nunca no prompt.
EXPANSAO_CONSULTA_DOMINIO = {
    r"\bheat\b(?!\.)|heated|temperatur|thermal|t[eé]rmic|calor|aquecid":
        "steady heat conduction is the Poisson equation: complete Poisson program with TPZMatPoisson on a CreateGeoMeshOnGrid mesh",
}

HEADERS_SISTEMA = {"math.h", "stdio.h", "stdlib.h", "string.h", "assert.h",
                   "time.h", "float.h", "limits.h", "ctype.h", "stddef.h"}

# ── Compilação do código gerado ───────────────────────────────────────────────
NEOPZ_PREFIXES = (
    Path.home() / "opt" / "neopz-develop",
    Path("/opt/neopz"),
)
NEOPZ_CXX           = "/opt/local/bin/g++"
TIMEOUT_COMPILACAO  = 60
TIMEOUT_BUILD       = 120
TIMEOUT_EXECUCAO    = 120
MAX_ERROS_RELATADOS = 5

CUTOFF_CLASSE_AUTOMATICA = 0.80
CUTOFF_METODO_AUTOMATICO = 0.78
CUTOFF_ENUM_AUTOMATICO   = 0.80

