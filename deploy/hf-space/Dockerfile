# Imagem do Assistente LabMeC para o Hugging Face Spaces (sdk: docker).
#
# Tudo o que o professor precisaria fazer à mão acontece aqui, uma vez, no
# build: compilar o NeoPZ (para o assistente checar e rodar o código que
# gera) e indexar o banco vetorial. O Space só precisa do segredo
# NVIDIA_API_KEY (e, opcionalmente, APP_USUARIO/APP_SENHA para o login).
FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential cmake ninja-build git ca-certificates patch \
        python3 python3-pip python3-venv \
        libgmsh-dev nlohmann-json3-dev libeigen3-dev libmetis-dev \
        liblapacke-dev libopenblas-dev \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir --break-system-packages "uv>=0.9,<0.10"

# O Spaces roda o contêiner como o usuário 1000
# A imagem do Ubuntu já traz o usuário 'ubuntu' com uid 1000: troca o nome
RUN usermod -l user -d /home/user -m ubuntu && groupmod -n user ubuntu
WORKDIR /app
COPY --chown=user . /app

# ── NeoPZ (develop pinado no submodule) ────────────────────────────────────
# Como no AGENTS.md: LAPACK + METIS + OpenMP, com os patches do Zero() da
# TPZSkylNSymMatrix e do LAPACK >= 3.9.1. Gmsh, nlohmann::json e Eigen vêm do
# apt para as receitas de integração (o NeoPZ em si fica sem USING_EIGEN).
RUN cd base_de_dados/neopz \
    && for p in skylnsym-zero lapack312; do patch -p1 < ../../patches/neopz-develop-$p.patch; done \
    && cmake -S . -B /tmp/neopz-build -G Ninja \
        -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/opt/neopz -DUSING_LAPACK=ON -DUSING_METIS=ON -DUSING_OMP=ON \
    && cmake --build /tmp/neopz-build -j"$(nproc)" \
    && cmake --install /tmp/neopz-build \
    && rm -rf /tmp/neopz-build

ENV NEOPZ_PREFIX=/opt/neopz \
    NEOPZ_CXX=g++ \
    EXECUTAR_CODIGO=1 \
    HF_HOME=/app/.cache/huggingface \
    UV_NO_CACHE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1 \
    PYTHONUTF8=1 \
    GRADIO_SERVER_NAME=0.0.0.0

# Daqui em diante tudo roda como o usuário do Spaces: assim não é preciso um
# chown -R no fim, que duplicaria a .venv (6 GB) numa camada nova da imagem.
RUN chown user:user /app && mkdir -p /app/logs && chown user:user /app/logs
USER user

# ── Dependências Python (versões travadas no uv.lock) ─────────────────────
RUN uv sync --frozen --no-dev

# ── Índice vetorial: headers, exemplos e wiki (baixa o modelo de embeddings) ─
ARG PULAR_INDICE=0
RUN if [ "$PULAR_INDICE" = "1" ]; then echo "índice pulado (teste local)"; else \
        uv run indexer.py && uv run indexer_wiki.py \
        && uv run python -c "from pipeline.config import RERANKER_MODEL as m; \
from sentence_transformers import CrossEncoder; CrossEncoder(m)"; \
    fi

# Os modelos já estão no cache da imagem: em execução não consulta o Hub
ENV HF_HUB_OFFLINE=1
EXPOSE 7860
CMD ["uv", "run", "--no-sync", "app.py"]
