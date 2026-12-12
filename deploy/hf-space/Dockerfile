# Imagem do Assistente LabMeC para o Hugging Face Spaces (sdk: docker).
#
# Tudo o que o professor precisaria fazer à mão acontece aqui, uma vez, no
# build: compilar o NeoPZ (para o assistente checar e rodar o código que
# gera) e indexar o banco vetorial. O Space só precisa do segredo
# NVIDIA_API_KEY (e, opcionalmente, APP_USUARIO/APP_SENHA para o login).
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential cmake ninja-build git ca-certificates patch \
    && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /uvx /bin/

# O Spaces roda o contêiner como o usuário 1000
RUN useradd -m -u 1000 user
WORKDIR /app
COPY --chown=user . /app

# ── NeoPZ (develop pinado no submodule) ────────────────────────────────────
# Só o patch do Zero() da TPZSkylNSymMatrix: sem LAPACK/METIS/MKL neste build,
# os outros patches não se aplicam. Os casos que dependem dessas bibliotecas
# aparecem como "indisponível" no rodapé, como em qualquer instalação sem elas.
RUN cd base_de_dados/neopz \
    && patch -p1 < ../../patches/neopz-develop-skylnsym-zero.patch \
    && cmake -S . -B /tmp/neopz-build -G Ninja \
        -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/opt/neopz \
    && cmake --build /tmp/neopz-build -j"$(nproc)" \
    && cmake --install /tmp/neopz-build \
    && rm -rf /tmp/neopz-build

ENV NEOPZ_PREFIX=/opt/neopz \
    NEOPZ_CXX=g++ \
    EXECUTAR_CODIGO=1 \
    HF_HOME=/app/.cache/huggingface \
    UV_CACHE_DIR=/app/.cache/uv \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1 \
    PYTHONUTF8=1 \
    GRADIO_SERVER_NAME=0.0.0.0

# ── Dependências Python (versões travadas no uv.lock) ─────────────────────
RUN uv sync --frozen --no-dev

# ── Índice vetorial: headers, exemplos e wiki (baixa o modelo de embeddings) ─
ARG PULAR_INDICE=0
RUN if [ "$PULAR_INDICE" = "1" ]; then echo "índice pulado (teste local)"; else \
        uv run indexer.py && uv run indexer_wiki.py \
        && uv run python -c "from pipeline.config import RERANKER_MODEL as m; \
from sentence_transformers import CrossEncoder; CrossEncoder(m)"; \
    fi

RUN mkdir -p /app/logs && chown -R user:user /app
USER user
EXPOSE 7860
CMD ["uv", "run", "--no-sync", "app.py"]
