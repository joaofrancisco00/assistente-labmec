# Notes for agents working on this repo

## Verification commands

- Lint (also run by the pre-commit hook): `uv run ruff check .`
  The hook can be installed with `cp tools/pre-commit .git/hooks/pre-commit`.
- Unit tests (also run by the pre-commit hook): `uv run python -m unittest discover -s tests`
- Build the reference recipes against the local NeoPZ install:
  ```bash
  cmake -S reference_solutions -B reference_solutions/build_develop \
        -DNeoPZ_DIR=$HOME/opt/neopz-develop/lib/cmake/neopz \
        -DCMAKE_CXX_COMPILER=/opt/local/bin/g++
  cmake --build reference_solutions/build_develop -j4
  ```
  Then run each binary in `reference_solutions/build_develop/` — compiling is not
  enough (e.g. PostProcessError and manual node allocation bugs only show at runtime).
  `gmsh_reader` needs the mesh path: `./gmsh_reader ../task_11_gmsh_reader/square.msh`.
- External-library integrations (Gmsh API, nlohmann::json, Eigen3, METIS/LAPACK/MKL/MUMPS):
  registry and CMake generation live in `pipeline/integracoes.py`; recipes are
  `reference_solutions/task_16..19` (built by the same CMakeLists only when the partner
  library is found). `task_20..23` are the LabMeC research-code patterns (custom
  `TPZMatCombinedSpacesT` material, manual time + Newton loops with `TPZMatWithMem`,
  convergence with `TLaplaceExample1`, refinement with `gRefDBase`); utilities card:
  `wiki_neopz/wiki/code/utilities.md`. Newton loops on a `TPZSkylNSymMatrix` need
  `patches/neopz-develop-skylnsym-zero.patch` or `SetIsDecomposed(ENoDecompose)` after each
  `Assemble`. NeoPZ itself should be built with
  `-DUSING_LAPACK=ON -DUSING_METIS=ON -DUSING_OMP=ON` after applying
  `patches/neopz-develop-lapack312.patch` (LAPACK >= 3.9.1 hidden Fortran string lengths
  + missing `cblas.h` outside MKL/macOS). With `-DUSING_EIGEN=ON` and no MKL also apply
  `patches/neopz-develop-eigen-spstruct.patch`: upstream `TPZSpStructMatrix` returns a
  `TPZEigenSparseMatrix` (symmetric, derives from `TPZSYsmpMatrix`) as `TPZFYsmpMatrix` and
  libpz does not compile; Eigen only backs the symmetric `TPZSSpStructMatrix`. Packages: MSYS2 `mingw-w64-ucrt-x86_64-{gmsh,nlohmann-json,eigen3,metis,openblas,catch}`,
  Ubuntu `libgmsh-dev nlohmann-json3-dev libeigen3-dev libmetis-dev liblapacke-dev libopenblas-dev catch2`.
  Check the environment without spending API quota:
  `uv run evals/eval_integracoes.py --receitas --executar` (the LLM run drops `--receitas`).
- Regenerate only the enum values index (no Chroma reindex): `uv run indexer.py --so-enums`
- Regenerate only the class→namespace index: `uv run indexer.py --so-namespaces`
  (needed once after pulling this change if `banco_chroma_develop/` predates it)
- Regenerate the inheritance index after changing `build_inheritance_index`: `uv run gerar_heranca.py`
  (the index now also records TPZ* template arguments of the bases, e.g. the `Interfaces...` pack of `TPZMatBase`)
- Reindex the wiki after editing `wiki_neopz/wiki/**`: `uv run indexer_wiki.py`
  (rebuilds only the `neopz_wiki` collection of `banco_chroma_develop/`).
- Benchmark, fully local and without spending API quota:
  `USAR_LOCAL=1 LLM_CACHE=1 uv run evals/eval_benchmark.py`
  (`--agente` for the agent mode, `--grupo com_receita|sem_receita|sondagem`, `--casos a,b`,
  `--executar` to also link and run the complete programs).
  Broader 60-case diagnostic suite: `LLM_CACHE=1 uv run --env-file .env evals/eval_diagnostico_amplo.py --executar`.
  Retrieval is exact and deterministic (`pipeline/banco.py` replaces Chroma's approximate
  HNSW search), so the same question always yields the same prompt and hits the cache.
- Slow determinism test (loads the index in 2 processes):
  `TESTE_DETERMINISMO=1 uv run python -m unittest tests.test_banco`
- RAG vs agent on one question: `uv run evals/compare_agente_rag.py "<question>" "<suffix>"`

## Conventions

- The assistant is used in English: prompts, wiki, recipes and UI are in English;
  intent detection (`pipeline/retrieval.py`) is bilingual. Terminal logs, README and
  Python identifiers/comments stay in Portuguese.
- Every recipe in `wiki_neopz/wiki/flows/` mirrors a `.cpp` in
  `reference_solutions/task_*/` (copy of the `.md` kept next to it).
- `GOOGLE_API_KEY` lives in `.env` (git-ignored); Gemini free tier is ~20 requests/day.
- Commits: no Devin watermark — no "Generated with Devin" line and no `Co-Authored-By` trailer.
  Message style: `type: resumo em portugues sem acentos` + body explaining the why.
