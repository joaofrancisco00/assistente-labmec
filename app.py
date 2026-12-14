"""
Interface web do Assistente LabMeC (Gradio).

Uso:
    uv run app.py
    # local:   http://localhost:7860
    # na rede: http://<ip-desta-maquina>:7860   (alunos do laboratório)

Notas de operação:
  - Uma geração por vez (concurrency_limit=1): o qwen2.5-coder:7b local
    serializa de qualquer jeito, e assim a fila fica explícita para o usuário.
  - Sem autenticação — pensado para a rede interna do laboratório.
  - Cada interação vai para logs/interacoes.jsonl (mesmo log do CLI).
"""
import os
import queue
import threading
from pathlib import Path

import gradio as gr

import dataclasses

from pipeline import (
    gerar_codigo,
    modelo_preciso_disponivel,
    obter_llm,
    _registrar_interacao,
)
from pipeline.feedback import registrar_comentario, registrar_voto, texto_do_like
from pipeline.exibicao import para_exibicao
from pipeline.config import NVIDIA_MODEL_PRECISO
from pipeline.agent import gerar_codigo_agente

# ── Carga única (modelos, índices, whitelists) ─────────────────────────────────
from pipeline.context import PipelineContext
_ctx = PipelineContext.load()

# ── Escolha do modelo (só com a chave da NVIDIA) ──────────────────────────────
# "Fast" é o modelo do .env; "Accurate" é o Kimi, que na reserva tirou 4.89
# contra ~3.85, mas leva minutos por resposta e às vezes fica sobrecarregado.
MODELO_RAPIDO = "Fast (Nemotron, ~20-30 s)"
MODELO_PRECISO = "Accurate (Kimi K3.1 Pro, 3-8 min)"
_OPCAO_MODELO = modelo_preciso_disponivel()
# O modo agente fica escondido por padrao: e experimental e confundia na demo.
# MOSTRAR_AGENTE=1 traz a opcao de volta.
_OPCAO_AGENTE = os.environ.get("MOSTRAR_AGENTE") == "1"
_ctx_preciso = None
_ERROS_INDISPONIVEL = ("503", "502", "504", "429", "degraded", "overloaded", "too many requests")


def _contexto_para(modelo: str):
    """Contexto com o LLM escolhido; o Kimi é criado só no primeiro uso."""
    global _ctx_preciso
    if modelo != MODELO_PRECISO or not _OPCAO_MODELO:
        return _ctx
    if _ctx_preciso is None:
        _ctx_preciso = dataclasses.replace(
            _ctx, llm=obter_llm(NVIDIA_MODEL_PRECISO), llm_rapido=_ctx.llm)
    return _ctx_preciso


# ── Formatação da resposta final ───────────────────────────────────────────────

def _rodape(resultado: dict) -> str:
    """Status de validação + fontes, no rodapé da resposta (Markdown)."""
    linhas = []

    if resultado["correcoes_automaticas"]:
        linhas.append("🔧 **Automatic fixes**: " + ", ".join(resultado["correcoes_automaticas"]))

    compilacao = resultado.get("compilacao", {"status": "nao_executada", "erros": []})

    if not resultado["valido"]:
        if resultado.get("erros_semanticos"):
            linhas.append("⚠️ **Semantic errors**: " + " | ".join(resultado["erros_semanticos"]))
        if resultado.get("erros_aridade"):
            linhas.append("⚠️ **Signature errors (arity)**: " + " | ".join(resultado["erros_aridade"]))
        if resultado["alucinacoes"]:
            linhas.append("⚠️ **Unverified classes**: " + ", ".join(resultado["alucinacoes"]))
        if resultado["includes"]:
            linhas.append("⚠️ **Unverified headers**: " + ", ".join(resultado["includes"].keys()))
        if resultado["includes_por_classe"]:
            linhas.append("⚠️ **Missing header**: " + ", ".join(
                f"{c} → {h}" for c, h in resultado["includes_por_classe"].items()))
        if resultado["metodos_suspeitos"]:
            linhas.append("⚠️ **Methods not found**: " + ", ".join(
                f"{c}::{m}" for c, m in resultado["metodos_suspeitos"]))
        if resultado.get("enums_invalidos"):
            linhas.append("⚠️ **Invalid enum values**: " + ", ".join(
                f"`{k}`" for k in resultado["enums_invalidos"]))
        # Erro de compilador é o único que a checagem de nomes não pega (método
        # de outra classe, assinatura errada) — vale mostrar a mensagem crua,
        # que diz exatamente onde está o problema
        if compilacao["erros"]:
            linhas.append("❌ **The compiler rejected the code**:\n" + "\n".join(
                f"- `{e}`" for e in compilacao["erros"]))
    elif compilacao["status"] == "ok":
        linhas.append("✅ **Compiled and verified** — g++ accepted the code, signatures match and no modeling rule was violated.")
    else:
        linhas.append("✅ **Names and signatures verified** — classes, headers, methods and arity really exist in NeoPZ.")

    execucao = resultado.get("execucao", {"status": "nao_executada"})
    if execucao["status"] == "ok":
        arquivos = ", ".join(f"`{a}`" for a in execucao.get("arquivos", []))
        linhas.append(f"▶️ **Executed** — the program ran and exited with code 0 in {execucao.get('tempo_s', 0)}s"
                      + (f"; files written: {arquivos}" if arquivos else "")
                      + ". The physical result is still not verified.")
    elif execucao["status"] == "resultado_inconsistente":
        linhas.append("⚠️ **The program ran, but the result is inconsistent**:\n" + "\n".join(
            f"- {problema}" for problema in execucao.get("problemas_resultado", [])))
    elif execucao["status"] in ("crash", "erro_execucao", "timeout", "erro_build", "timeout_build"):
        detalhe = {"crash": f"crashed ({execucao.get('sinal', '')})",
                   "erro_execucao": f"exited with code {execucao.get('codigo_saida')}",
                   "timeout": "did not finish within the time limit",
                   "erro_build": "failed to link", "timeout_build": "took too long to build"}[execucao["status"]]
        saida = execucao.get("saida") or "\n".join(execucao.get("erros", []))
        linhas.append(f"⚠️ **Compiled, but the program {detalhe}**"
                      + (f":\n```\n{saida}\n```" if saida else ""))

    if resultado["classes_legado"]:
        dicas = [f"{c} → prefer {_ctx.renames[c]}" if c in _ctx.renames else c
                 for c in resultado["classes_legado"]]
        linhas.append("⚠️ **Old API used**: " + ", ".join(dicas))

    # A classe existe no NeoPZ, mas o header não está instalado nesta máquina —
    # o código não compila aqui, e isso NÃO é alucinação do modelo. O selo acima
    # já não diz "Compilado" nesse caso (a compilação é pulada), mas o usuário
    # precisa saber por que o código não vai passar no compilador dele.
    if resultado.get("classes_indisponiveis"):
        linhas.append("⚠️ **Class outside this NeoPZ installation**: " + ", ".join(
            f"{c} ({m})" for c, m in sorted(resultado["classes_indisponiveis"].items())
        ) + " — the class exists in NeoPZ, but its header is not installed here, "
            "so this code does not compile on this machine")

    if resultado.get("classes_usuario"):
        linhas.append("ℹ️ **Classes defined in the answer** (not part of NeoPZ): "
                      + ", ".join(f"{n} (derived from {', '.join(b)})"
                                  for n, b in resultado["classes_usuario"].items()))

    # Código de teste/benchmark não é exemplo de uso da biblioteca: compila,
    # mas o CMake o transforma em executável separado, nunca na libpz. Ele só
    # chega aqui quando a API real não tinha nada melhor a oferecer — dizer
    # isso é mais honesto do que listá-lo no rodapé como fonte qualquer.
    if resultado.get("fontes_nao_api"):
        linhas.append("ℹ️ **Test/benchmark sources**: " + ", ".join(
            f"`{Path(f).name}`" for f in resultado["fontes_nao_api"]
        ) + " — this is NeoPZ test code, not the library: useful to understand "
            "the class, not as a canonical usage example")

    fontes = ", ".join(sorted(Path(f).name for f in resultado["fontes"]))
    linhas.append(f"📄 **Sources** ({resultado['tentativas']} attempt(s)): {fontes}")

    return "\n\n---\n" + "\n\n".join(linhas)


# ── Feedback 👍/👎 ─────────────────────────────────────────────────────────────

def _registrar_feedback(data: gr.LikeData):
    """
    Voto do usuário numa resposta → logs/feedback.jsonl. É o sinal que
    nenhuma whitelist captura: resposta '✅ validada' porém errada na física
    aparece aqui como 👎. Devolve o id da resposta votada com 👎 (ou "" num
    👍) para o campo de comentário saber a que resposta se refere.
    """
    try:
        rid = registrar_voto(bool(data.liked), texto_do_like(data.value))
        print(f"  {'👍' if data.liked else '👎'} feedback registrado")
        return "" if data.liked else rid
    except Exception as e:
        print(f"  (feedback falhou: {e})")
        return ""


def _registrar_comentario(rid, comentario):
    if not rid:
        return gr.update(), "_Click 👎 on an answer first; the comment goes with that vote._"
    try:
        if registrar_comentario(rid, comentario):
            return gr.update(value=""), "_Thanks, the comment was saved with your 👎._"
        return gr.update(), "_The comment is empty._"
    except Exception as e:
        print(f"  (comentário falhou: {e})")
        return gr.update(), "_The comment could not be saved._"


# ── Função de chat (generator: streaming na interface) ─────────────────────────

def responder(mensagem, historico_ui, usar_agente=False, modelo=MODELO_RAPIDO):
    # Só a exibição muda (ver pipeline/exibicao.py); o log guarda a resposta original
    for parcial in _responder(mensagem, historico_ui, usar_agente, modelo):
        yield para_exibicao(parcial)


def _responder(mensagem, historico_ui, usar_agente=False, modelo=MODELO_RAPIDO):
    # histórico do Gradio (messages) -> pares (pergunta, resposta) do pipeline
    pares = []
    pergunta_anterior = None
    for m in historico_ui or []:
        conteudo = m.get("content") if isinstance(m, dict) else getattr(m, "content", "")
        papel = m.get("role") if isinstance(m, dict) else getattr(m, "role", "")
        if not isinstance(conteudo, str):
            continue
        if papel == "user":
            pergunta_anterior = conteudo
        elif papel == "assistant" and pergunta_anterior is not None:
            # remove o rodapé de validação do turno anterior — não é conteúdo
            pares.append((pergunta_anterior, conteudo.split("\n\n---\n")[0]))
            pergunta_anterior = None

    fila = queue.Queue()
    resultado_final = {}

    def rodar(ctx):
        funcao = gerar_codigo_agente if usar_agente else gerar_codigo
        return funcao(
            mensagem, ctx,
            historico=pares,
            on_evento=lambda tipo, texto: fila.put((tipo, texto)),
        )

    def trabalhar():
        try:
            ctx = _contexto_para(modelo)
            try:
                resultado = rodar(ctx)
            except Exception as e:
                # Kimi fora do ar ou com fila cheia no catálogo: responde com o rápido
                if ctx is _ctx or not any(t in str(e).lower() for t in _ERROS_INDISPONIVEL):
                    raise
                print(f"  ⚠️  Modelo preciso indisponível ({type(e).__name__}); usando o rápido.")
                resultado = rodar(_ctx)
                resultado["modelo_fallback"] = True
            resultado_final.update(resultado)
        except Exception as e:
            fila.put(("erro", f"{type(e).__name__}: {e}"))
        finally:
            fila.put(None)

    threading.Thread(target=trabalhar, daemon=True).start()

    texto = ""
    status = ""
    yield "🔎 _Searching the NeoPZ documentation..._"
    while True:
        item = fila.get()
        if item is None:
            break
        tipo, conteudo = item
        if tipo == "tentativa":
            texto = ""  # nova tentativa recomeça o texto
            status = "" if conteudo == "1" else f"🔁 _Attempt {conteudo} (fixing problems from the previous one)..._"
            yield status or "✍️ _Generating..._"
        elif tipo == "token":
            texto += conteudo
            yield (status + "\n\n" if status else "") + texto
        elif tipo == "status":
            status = f"_{conteudo}_"
            yield status + "\n\n" + texto
        elif tipo == "erro":
            yield f"⚠️ Internal error: {conteudo}"
            return

    if resultado_final:
        _registrar_interacao(mensagem, resultado_final)
        cmake = resultado_final.get("cmake") if resultado_final["valido"] else ""
        if resultado_final.get("modelo_fallback"):
            aviso = "> ⚠️ The accurate model was unavailable, so this answer came from the fast one.\n\n"
        elif modelo == MODELO_PRECISO and _OPCAO_MODELO:
            aviso = "_Answered by the accurate model (Kimi K3.1 Pro)._\n\n"
        else:
            aviso = ""
        yield (aviso + resultado_final["resposta"] + (f"\n\n{cmake}" if cmake else "")
               + _rodape(resultado_final))


# ── App ────────────────────────────────────────────────────────────────────────

_theme = gr.themes.Soft(
    primary_hue="indigo",
    secondary_hue="slate",
    neutral_hue="slate",
)

demo = gr.ChatInterface(
    responder,
    title="🤖 LabMeC Assistant — NeoPZ",
    chatbot=gr.Chatbot(
        render_markdown=True,
        avatar_images=[None, "🤖"],
        height=600,
    ),
    textbox=gr.Textbox(
        placeholder="E.g.: How do I create a 2D mesh with TPZGeoMeshTools?",
        container=False,
        scale=7,
    ),
    fill_height=True,
    description=(
        "Code assistant for the **NeoPZ** library, with strict validation: "
        "classes, headers, methods, number of arguments and semantic rules are "
        "checked against the real source code, and the code also goes through "
        "the g++ compiler. The footer shows the detailed validation result."
    ),
    # Com additional_inputs o Gradio exige cada exemplo como lista
    # (mensagem, depois os valores dos inputs extras; os omitidos ficam no padrão).
    examples=[
        ["Create a 2D geometric mesh using TPZGeoMeshTools and then a computational mesh with TPZCompMesh to solve a Poisson problem. Show the complete code with all the necessary includes."],
        ["Write complete C++ code with NeoPZ to solve a 2D linear elasticity problem, with all the necessary includes."],
        ["Write complete C++ code with NeoPZ to solve a 2D Darcy problem in the mixed formulation (flux and pressure), with all the necessary includes."],
        ["What is the TPZGeoMesh class and what is it for?"],
    ],
    additional_inputs=[
        gr.Checkbox(label="Use Autonomous Agent (the LLM searches and compiles the code on its own before answering; requires Gemini — with the local model the standard pipeline is used)", value=False, visible=_OPCAO_AGENTE),
        gr.Radio(
            [MODELO_RAPIDO, MODELO_PRECISO], value=MODELO_RAPIDO, label="Model",
            info="Accurate makes far fewer API mistakes but takes minutes per answer and always answers in English.",
            visible=_OPCAO_MODELO,
        ),
    ],
)

# Habilita os botões 👍/👎 nas respostas. Protegido: se a API mudar numa
# versão futura, o app sobe sem feedback em vez de quebrar.
# Depois de um 👎, um comentário curto opcional vai junto no feedback.jsonl.
try:
    with demo:
        _ultimo_dislike = gr.State("")
        demo.chatbot.like(_registrar_feedback, None, _ultimo_dislike)
        with gr.Row():
            _comentario = gr.Textbox(
                placeholder="Optional: after a 👎, say briefly what was wrong (e.g. 'method X does not exist')",
                show_label=False, max_lines=2, scale=6,
            )
            _enviar = gr.Button("Send comment", scale=1)
        _aviso_comentario = gr.Markdown("")
        _enviar.click(_registrar_comentario, [_ultimo_dislike, _comentario],
                      [_comentario, _aviso_comentario])
except Exception as _e:
    print(f"⚠️  Botões de feedback indisponíveis nesta versão do Gradio: {_e}")

def _login():
    """Login opcional (ex.: Space público): só liga com APP_USUARIO e APP_SENHA."""
    import os
    usuario, senha = os.environ.get("APP_USUARIO"), os.environ.get("APP_SENHA")
    return (usuario, senha) if usuario and senha else None


if __name__ == "__main__":
    demo.queue(default_concurrency_limit=1).launch(
        server_name="0.0.0.0", server_port=7860, theme=_theme, auth=_login(),
    )

