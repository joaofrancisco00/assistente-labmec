"""Monta a pasta que vira o Space do Hugging Face (sdk: docker).

Copia só os arquivos versionados (inclusive os do submodule do NeoPZ, que o
Hub não baixa sozinho), põe o Dockerfile e o README do Space na raiz e deixa
o .env de fora. Depois é só subir a pasta com `hf upload`.

Uso:  uv run deploy/hf-space/montar_space.py [pasta_destino]
"""

import shutil
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
AQUI = Path(__file__).resolve().parent


def arquivos_versionados() -> list[str]:
    """Lista os arquivos do git, incluindo os do submodule base_de_dados/neopz."""
    saida = subprocess.run(
        ["git", "ls-files", "--recurse-submodules", "-z"],
        cwd=RAIZ, check=True, capture_output=True,
    ).stdout.decode("utf-8")
    return [c for c in saida.split("\0") if c]


def main() -> None:
    destino = Path(sys.argv[1] if len(sys.argv) > 1 else RAIZ.parent / f"{RAIZ.name}-space")
    destino = destino.resolve()
    if destino == RAIZ or RAIZ in destino.parents:
        sys.exit("O destino precisa ficar fora do repositório.")
    if destino.exists():
        shutil.rmtree(destino)

    caminhos = arquivos_versionados()
    if not any(c.startswith("base_de_dados/neopz/") for c in caminhos):
        sys.exit("Submodule do NeoPZ vazio: rode `git submodule update --init` antes.")

    for rel in caminhos:
        origem = RAIZ / rel
        if not origem.is_file() or rel == ".env":
            continue
        alvo = destino / rel
        alvo.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(origem, alvo)

    # O README do projeto vira README_projeto.md; o do Space (com o cabeçalho
    # que o Hub lê) assume a raiz, junto com o Dockerfile.
    if (destino / "README.md").exists():
        (destino / "README.md").rename(destino / "README_projeto.md")
    shutil.copy2(AQUI / "README_SPACE.md", destino / "README.md")
    shutil.copy2(AQUI / "Dockerfile", destino / "Dockerfile")

    total = sum(f.stat().st_size for f in destino.rglob("*") if f.is_file())
    print(f"Pasta do Space pronta em {destino} ({len(caminhos)} arquivos, {total / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
