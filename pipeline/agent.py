from langchain_classic.agents import AgentExecutor, create_tool_calling_agent
from langchain_core.prompts import ChatPromptTemplate
from .agent_tools import obter_todas_ferramentas
from . import _emitir, _recursos_validacao, _resultado_de, _verificar_resposta, gerar_codigo
from .config import OLLAMA_MODEL
from .context import PipelineContext
from .prompt import _formatar_contexto
from .retrieval import _recuperar_contexto
from .traducao import consulta_para_busca, parece_portugues
from .validation import _resposta_contem_codigo

def _resultado_sem_verificacao(resposta: str, fontes: set, llm=None) -> dict:
    v = {"resposta": resposta, "alucinacoes": [], "erros_aridade": [], "erros_semanticos": [],
         "includes": {}, "includes_por_classe": {}, "metodos_suspeitos": [], "enums_invalidos": {},
         "namespaces_faltando": {},
         "compilacao": {"status": "nao_executada", "erros": [], "ignorados": 0},
         "execucao": {"status": "nao_executada"}, "cmake": "",
         "classes_legado": [], "classes_indisponiveis": {}, "classes_usuario": {},
         "correcoes_automaticas": []}
    return _resultado_de(v, False, fontes, 1, llm)


_MODELOS_LOCAIS = ("OllamaLLM", "ChatOllama", "Ollama")


def _modelo_local(llm) -> bool:
    return type(llm).__name__ in _MODELOS_LOCAIS


def gerar_codigo_agente(pergunta: str, ctx: PipelineContext, historico: list = None, on_evento=None) -> dict:
    llm = ctx.llm
    if _modelo_local(llm):
        print(f"  ℹ️  Modo agente indisponível com o modelo local ({OLLAMA_MODEL}): "
              "ele não chama ferramentas — usando o pipeline RAG")
        _emitir(on_evento, "status",
                "ℹ️ The Agent needs a cloud API (NVIDIA NIM, Gemini, or OpenAI-compatible — "
                "the local model does not call tools) — answering with the standard pipeline instead.")
        return gerar_codigo(pergunta, ctx, historico=historico, on_evento=on_evento)
    if hasattr(llm, "max_retries"):
        llm = llm.model_copy(update={"max_retries": 4})
    
    estado_agente = {}
    try:
        tools = obter_todas_ferramentas(ctx, pergunta, estado=estado_agente)
        # Validação simples se o modelo suporta
        llm.bind_tools(tools)
    except Exception:
        return _resultado_sem_verificacao(
            "⚠️ Error: the current model does not support Tool Calling (Function Calling). "
            "Switch to a cloud API model (e.g. NVIDIA NIM or Gemini) to use the Agent.", set(), llm)

    if on_evento:
        on_evento("status", "🔎 Retrieving NeoPZ context for the agent...")
    consulta, traduzida = consulta_para_busca(pergunta, llm)
    h_docs, e_docs, w_docs, fontes = _recuperar_contexto(
        consulta, ctx.headers_db, ctx.examples_db, ctx.wiki_db,
        cortes=traduzida or not parece_portugues(consulta))
    contexto = _formatar_contexto(h_docs, e_docs, w_docs)

    prompt = ChatPromptTemplate.from_messages([
        ("system",
         "{system_base}\n\n"
         "You are a Senior Software Engineer specialized in C++ and in the 'NeoPZ' Finite Element library.\n"
         "Your mission is to help the user by generating clean, error-free C++ code that compiles perfectly.\n"
         "GOLDEN RULES:\n"
         "1. Generated code must be placed in Markdown blocks (```cpp ... ```).\n"
         "2. Below you have already received a RETRIEVED CONTEXT with class declarations, real examples and wiki recipes relevant to the question. Use it as your main basis — the recipes are complete code already verified by compilation.\n"
         "   Only call the search tools (`get_class_declaration`, `search_code_examples`, `search_wiki_docs`) if something essential is missing from the context, or to understand a compiler error.\n"
         "3. ALWAYS test your code with the `test_compilation` tool BEFORE giving the final answer.\n"
         "   - If the compiler returns errors, you MUST analyze the error, use tools if needed, and test again with the fixes.\n"
         "   - You may only finish and give your definitive answer once the compilation test returns 'SUCCESS', or after 4 failed attempts.\n"
         "4. Respect the requested format strictly:\n"
         "   - If the user asks for a short SNIPPET (not a full program), write ONLY the snippet (do NOT wrap it in `int main()` with dummy `nullptr` meshes — `test_compilation` validates snippets without `main()`).\n"
         "   - If the user asks a purely conceptual/explanatory question (e.g. 'Explain class X'), explain its real methods clearly without writing dummy class redefinitions (`class TPZFoo {{ ... }};`) inside ```cpp blocks.\n"
         "5. NEVER state in your final answer that the code 'was compiled', 'compiled successfully', or 'executed successfully' — the interface appends the official verification badge automatically.\n"
         "6. Always answer in English.\n"
        ),
        ("system", "RETRIEVED CONTEXT:\n{contexto}"),
        ("placeholder", "{chat_history}"),
        ("human", "{input}"),
        ("placeholder", "{agent_scratchpad}"),
    ])
    prompt = prompt.partial(contexto=contexto, system_base=ctx.system_base or "")

    agent = create_tool_calling_agent(llm, tools, prompt)
    agent_executor = AgentExecutor(
        agent=agent,
        tools=tools,
        verbose=True,
        max_iterations=10,
        handle_parsing_errors=True
    )
    
    if on_evento:
        on_evento("status", "🤖 The Agent is reasoning (follow the tool calls in the terminal)...")
    
    resposta_final = ""
    houve_erro = False
    fontes_usadas = set(fontes)
    
    try:
        # Chat history parser
        chat_history = []
        if historico:
            for p, r in historico:
                chat_history.append(("human", p))
                chat_history.append(("ai", r))
                
        # Invoke não streama o raciocínio no frontend nativamente de forma simples (só no stdout do terminal)
        # O usuário que acionou do terminal verá as ferramentas rodando!
        res = agent_executor.invoke({"input": pergunta, "chat_history": chat_history})
        resposta_final = res["output"]
        if isinstance(resposta_final, list):
            resposta_final = "".join(p.get("text", "") if isinstance(p, dict) else str(p)
                                     for p in resposta_final)
        if not _resposta_contem_codigo(resposta_final):
            parou_limite = "Agent stopped due to max iterations" in (resposta_final or "")
            codigo_recuperado = estado_agente.get("ultimo_valido") or estado_agente.get("ultimo_testado")
            if codigo_recuperado:
                if parou_limite:
                    resposta_final = codigo_recuperado.strip()
                else:
                    resposta_final = f"{resposta_final.rstrip()}\n\n{codigo_recuperado}".strip()
            elif parou_limite:
                return gerar_codigo(pergunta, ctx, historico=historico, on_evento=on_evento)
    except Exception as e:
        houve_erro = True
        resposta_final = f"⚠️ Internal error in the agent reasoning: {e}"
    
    if on_evento:
        on_evento("status", "🏁 The Agent finished and produced its final answer.")
    
    if houve_erro:
        return _resultado_sem_verificacao(resposta_final, fontes_usadas, llm)

    v = _verificar_resposta(resposta_final, **_recursos_validacao(ctx), pergunta=pergunta,
                            on_evento=on_evento)
    return _resultado_de(v, v["valido"], fontes_usadas, 1, llm)
