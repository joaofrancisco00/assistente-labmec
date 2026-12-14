# Assistente LabMeC — NeoPZ

> **Branch `neopz-develop`** — valida contra o NeoPZ do branch `develop`
> (`852a5116c`, 2026-06-19). A branch `main` valida contra `4c6b6d277`
> (2022-03-18). Detalhes e o estado da verificação em
> [Qual NeoPZ esta branch valida](#qual-neopz-esta-branch-valida).

Assistente de código para a biblioteca de elementos finitos
[NeoPZ](https://github.com/labmec/neopz), com **validação anti-alucinação**:
toda resposta é conferida contra o código-fonte real do NeoPZ (classes,
headers e métodos), com correção automática e receitas verificadas por
compilação.

Roda 100% local (Ollama + qwen2.5-coder:7b) — nenhum dado sai da máquina.

---

## Como baixar e fazer funcionar

### 1. Pré-requisitos

Antes de tudo, instale na sua máquina:

- **Python 3.10+** — [python.org](https://www.python.org/downloads/)
- **Ollama** — [ollama.com/download](https://ollama.com/download) (abra o app após instalar)
- **Git** — já vem no macOS; no Linux: `sudo apt install git`
- **16 GB de RAM** recomendados (o modelo consome ~5 GB)

### 2. Clonar o repositório

```bash
git clone --recursive https://github.com/joaofrancisco00/assistente-labmec.git
cd assistente-labmec
git checkout neopz-develop
```

> O `--recursive` é essencial: ele baixa o código-fonte do NeoPZ como
> submodule na pasta `base_de_dados/neopz/`.

### 3. Instalar dependências e baixar o modelo

```bash
./setup.sh
```

Esse script instala o gerenciador de pacotes `uv` (se necessário), cria o ambiente virtual (`.venv`), instala as bibliotecas
fixadas em `uv.lock` e baixa o modelo `qwen2.5-coder:7b` no Ollama.

### 4. Indexar o banco de dados

```bash
uv run indexer.py        # indexa headers e exemplos do NeoPZ (~1 min)
uv run indexer_wiki.py   # indexa a wiki curada (receitas e conceitos)
```

> Se você recebeu a pasta do projeto **com** `banco_chroma_develop/` já
> pronto (ex: zip/pendrive), pode pular este passo.

### 5. Rodar o assistente

**Terminal** (modo direto):

```bash
uv run python -m pipeline
```

**Interface web**:

```bash
caffeinate -i uv run app.py
```

Acesse no navegador: `http://localhost:7860`

### Escolhendo o provedor de LLM (Local, NVIDIA NIM, Gemini ou OpenAI-compatible)

O assistente **mantém o modo 100% local (Ollama) como padrão** sempre que nenhuma chave de API estiver definida. Para acelerar as respostas (~5–15s) e habilitar o **Modo Agente**, você pode usar uma API externa configurando variáveis de ambiente (ou um arquivo `.env` a partir de `.env.example`):

| Modo | Variáveis de ambiente | Observação |
|---|---|---|
| **Local (padrão)** | *(nenhuma chave)* ou `USAR_LOCAL=1` | Roda 100% local via Ollama (`qwen2.5-coder:7b`) |
| **NVIDIA NIM (grátis p/ pesquisa)** | `NVIDIA_API_KEY=nvapi-...` *(opcional: `NVIDIA_MODEL`, `NVIDIA_THINKING=1`)* | Crie a chave em `build.nvidia.com`; padrão: `nvidia/nemotron-3.5-super-vl-120b-a12b` (~10–15s) |
| **Google Gemini** | `GOOGLE_API_KEY=...` *(opcional: `GEMINI_MODEL`, `ROTEAMENTO_HIBRIDO=0`)* | Usa `ChatGoogleGenerativeAI` |
| **OpenAI-compatible** *(DeepSeek, OpenRouter, Groq, OpenAI)* | `LLM_API_KEY=...`, `LLM_BASE_URL=...`, `LLM_MODEL=...` | Tem prioridade sobre `NVIDIA_API_KEY` e `GOOGLE_API_KEY` |

Exemplos:

```bash
# Usando .env (ex.: com NVIDIA_API_KEY)
uv run --env-file .env app.py

# Forçando o modelo local mesmo com chaves configuradas no ambiente
USAR_LOCAL=1 uv run app.py
```

Em caso de erro temporário da API remota (`429`, `502`, `503`, `504`), o pipeline aciona o Ollama local automaticamente como fallback. Com modelos NVIDIA NIM no modo rápido (`NVIDIA_THINKING=0`), a Tentativa 1 roda rápida (~10–15s) e, se houver retry, a Tentativa 2+ ativa automaticamente o raciocínio profundo (`ESCALONAR_THINKING=1`, padrão; defina `ESCALONAR_THINKING=0` para desativar). Opcionalmente, `ESCALONAR_AGENTE=1` aciona o modo Agente caso todas as tentativas do RAG falhem.

Com modelos via API compatível com OpenAI (NVIDIA NIM/OpenAI), o modelo pode consultar o NeoPZ antes de responder: as ferramentas `listar_metodos(classe)`, `assinatura(classe, metodo)` e `buscar_card(classe)` respondem a partir dos índices locais (herança incluída), até `CONSULTA_MAX_CHAMADAS` chamadas (padrão 6) por tentativa. Fica ligado por padrão; `CONSULTA_FERRAMENTAS=0` desliga. Nesse modo a resposta aparece de uma vez, sem streaming.

### Entendendo os selos de validação

Toda resposta vem com um selo no rodapé:

| Selo | Significado |
|---|---|
| ✅ Compilado | O g++ aceitou o código — classes, métodos e assinaturas existem de verdade |
| ✅ Nomes verificados | Classes/headers/métodos existem no NeoPZ, mas assinaturas não foram checadas |
| ❌ O compilador recusou | Vem com a mensagem do g++ — o modelo errou algo |

> Nenhum selo verifica o **resultado físico** da simulação; revise antes de usar.

---

## Estrutura do projeto

| Caminho | O que é |
|---|---|
| `pipeline/` | Pipeline RAG: recuperação → geração → validação → correção → retry (`__init__.py`), modo agente (`agent.py`, `agent_tools.py`), compilação, regras semânticas (`rules/semantic.yaml`) |
| `app.py` | Interface web (Gradio) |
| `pipeline/cpp_parser.py` | Parser heurístico dos headers C++ (whitelists, chunks) |
| `indexer.py` / `indexer_wiki.py` | Indexação (código NeoPZ / wiki curada) |
| `renames.json` | Mapa curado classe antiga → atual (editável à mão) |
| `wiki_neopz/` | Wiki curada (receitas, catálogo de materiais, conceitos) |
| `reference_solutions/` | Receitas canônicas + `CMakeLists.txt` de verificação |
| `header_index/` | Tabela determinística para o corretor automático de `#include` |
| `banco_chroma_develop/` | Índice vetorial + whitelists (gerado; fora do git) |
| `base_de_dados/neopz/` | Código do NeoPZ (submodule pinado em `852a5116c`) |
| `evals/` | Benchmarks e diagnósticos (`eval_benchmark.py`, `eval_diagnostico_amplo.py`, `compare_agente_rag.py`, testes de prosa e snippets) |
| `logs/` | Logs de interações e resultados de benchmark |
| `tests/` | Testes de regressão (`python3 -m unittest discover -s tests`) |

## Curadoria

A qualidade do assistente depende da wiki curada em `wiki_neopz/wiki/`. Ela
está organizada em 3 categorias:

| Pasta | Conteúdo | Prioridade |
|---|---|---|
| `flows/` | Receitas completas com código compilável | ⭐ Alta |
| `concepts/` | Conceitos teóricos e catálogo de materiais | Média |
| `code/` | Descrições de classes e módulos | Média |

### Como adicionar uma receita nova

1. Escreva o `.cpp` em `reference_solutions/task_XX/`
2. **Compile e execute** contra o NeoPZ (ver seção abaixo)
3. Espelhe como `.md` em `wiki_neopz/wiki/flows/`
4. Rode `uv run indexer_wiki.py`

### Como adicionar uma renomeação de classe

Edite `renames.json` (API antiga → atual). Só é aplicada se o destino existir
na whitelist.

### Como rodar o benchmark

Antes e depois de mudar prompt, receitas ou índice, rode:

```bash
uv run evals/eval_benchmark.py                        # 18 casos padrão, pipeline RAG
uv run evals/eval_benchmark.py --agente               # mesmos casos, modo agente
uv run evals/eval_benchmark.py --grupo sem_receita    # só os casos sem receita
uv run evals/eval_benchmark.py --grupo sondagem       # 11 casos difíceis de generalização
uv run evals/eval_benchmark.py --casos snippet_vtk    # casos específicos
uv run evals/eval_benchmark.py --executar             # também executa os programas completos
uv run evals/eval_diagnostico_amplo.py --executar     # bateria ampla de 60 casos (10 categorias)
```

Acusa regressão silenciosa se a nota cair. O placar sai separado em dois
grupos: **com receita** (Poisson, elasticidade e Darcy 2D, que têm receita
quase idêntica em `wiki/flows/` e medem se o modelo segue a receita) e **sem
receita** (3D, refinamento, H(div), snippets e perguntas conceituais, que
medem generalização). Cada rodada vai para `logs/eval_<data>.json` (ou
`logs/eval_agente_<data>.json`), com as respostas completas.

Se você mexeu só em código determinístico (corretores, validação, regras
semânticas, selo do rodapé), rode com o **cache do LLM** para não gastar a
cota do Gemini nem esperar o modelo local:

```bash
LLM_CACHE=1 uv run evals/eval_benchmark.py
```

As respostas ficam em `.cache/llm_cache.sqlite`, indexadas pelo prompt exato e
pelo modelo: mudou prompt, índice, receitas ou modelo, a chamada vai ao LLM de
verdade. Para começar do zero, apague esse arquivo. O cache é **só para
desenvolvimento**: não ligue no `app.py`, ou os alunos receberiam sempre a
mesma resposta (inclusive uma ruim) para a mesma pergunta.

### Fila de revisão a partir do uso real

No app, cada 👍/👎 vai para `logs/feedback.jsonl` com o id da resposta. Depois de
um 👎, a caixa "Send comment" grava um comentário curto opcional junto com o voto.
A fila junta isso com `logs/interacoes.jsonl`:

```bash
uv run evals/fila_revisao.py montar            # gera evals/curadoria/fila_revisao/index.html
uv run evals/fila_revisao.py decidir <id> aprovar   # ou --arquivo decisoes.json exportado da página
uv run evals/fila_revisao.py promover <id>      # rascunho de receita (compila e roda) ou de caso de teste
```

- **Candidato a receita:** resposta que compilou, executou e recebeu 👍.
- **Candidato a teste ou regra:** 👎 com comentário.

O texto sai sem caminhos locais e sem e-mails, e perguntas repetidas são
agrupadas. A pasta `fila_revisao/` não vai para o git.

Para promover um item, ele precisa ter sido aprovado por uma pessoa. O rascunho
de receita fica em `reference_solutions/rascunho_*/`, e o `.md` dele fica em
`fila_revisao/rascunhos/`. Nada é escrito na wiki: mover o rascunho para lá é
trabalho manual de curadoria.

#### Memória de respostas aprovadas

Uma resposta aprovada também pode entrar direto no contexto de perguntas parecidas,
sem virar receita:

```bash
uv run evals/fila_revisao.py memorizar <id>   # recompila e roda; só guarda se rodar
uv run indexer_wiki.py                        # indexa memoria_aprovada/ junto com a wiki
```

A resposta vai para `memoria_aprovada/` (fora do git: são dados desta instalação).
Na busca, a pergunta nova é comparada com a pergunta da resposta memorizada (não com
o código), e só a mais parecida entra, se o reranker der nota ≥ `MEMORIA_MIN_SCORE`
(padrão 3.0). `MEMORIA_RESPOSTAS=0` desliga. Medido com 13 respostas do conjunto de
desenvolvimento e 15 perguntas reescritas (`--conjunto parafrase`): casos com todos os
checks 13 → 14 de 15, checagens 123 → 131 de 132, tempo médio 149 → 63 s.

## Compilando as receitas (verificação)

```bash
cmake -S reference_solutions -B reference_solutions/build \
      -DNeoPZ_DIR=/opt/neopz/lib/cmake/neopz \
      -DCMAKE_CXX_COMPILER=/opt/local/bin/g++
cmake --build reference_solutions/build -j4
```

Ajuste `NeoPZ_DIR` para a instalação local do NeoPZ. **Use o mesmo compilador
que compilou o NeoPZ.**

## Checagem de compilação no pipeline

Se houver uma instalação do NeoPZ na máquina, o pipeline **compila**
(só sintaxe, sem gerar binário) o código C++ que o modelo produz.

Por padrão, procura a instalação em `~/opt/neopz-develop` ou `/opt/neopz`
e o compilador em `/opt/local/bin/g++`. Para apontar outro local:

```bash
export NEOPZ_PREFIX=/caminho/onde/instalou/neopz
export NEOPZ_CXX=/caminho/do/compilador
```

Sem NeoPZ instalado, a checagem fica desligada em silêncio: o selo volta a
ser `✅ Nomes verificados`. **Falta de compilador nunca reprova uma resposta.**

### Execução do programa gerado (opcional)

Com `EXECUTAR_CODIGO=1`, quando a resposta é um programa completo (um único
bloco com `main`) e compila, o pipeline também o **linka contra a `libpz` e
executa** numa pasta temporária, com timeout. O rodapé mostra `▶️ Executed`
(com os arquivos gravados, ex.: o `.vtk`). Se o programa quebrar (crash,
código de saída ≠ 0, timeout), a resposta é reprovada e o modelo recebe uma
nova tentativa com a saída do programa e, quando o NeoPZ para num
`DebugStop()`, o trecho do código-fonte do NeoPZ onde a checagem falhou.

Mesmo com código de saída 0, o resultado passa por checagens de bom senso no
`.vtk`: arquivo pedido e não gravado, malha com 0 pontos, valores NaN/Inf e
campo zerado enquanto outro não está (ex.: `TPZElasticity2D(id)` +
`SetElasticity` grava `SigmaX`/`SigmaY` zerados com deslocamento não nulo).
Isso não verifica se o resultado está *certo*, só se é coerente.

```bash
EXECUTAR_CODIGO=1 caffeinate -i uv run app.py
```

Fica **desligado por padrão**: liga a execução de código gerado pelo modelo
na máquina do servidor. Respostas com programa completo também trazem um
`CMakeLists.txt` pronto (`find_package(NeoPZ)` + `NeoPZ::pz`) para o aluno
compilar na própria máquina.

## Solução de problemas

| Problema | Solução |
|---|---|
| "Connection refused" / resposta não sai | O Ollama não está rodando: abra o app ou `ollama serve` |
| `whitelist.txt não encontrada` | Rode `uv run indexer.py` |
| Wiki não usada nas respostas | Rode `uv run indexer_wiki.py` |
| Respostas ignorando instruções | Confira o aviso de "Prompt grande" no terminal |
| Respostas muito lentas | Feche aplicativos pesados para liberar RAM (ver Monitor de Atividade) |
| Segundo usuário "travado" na web | É a fila: uma geração por vez |
