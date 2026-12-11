# Avaliacao das perguntas do proprio NeoPZ (sem bibliotecas externas)

O que foi medido: as perguntas de `eval_benchmark.py`, que so tratam do NeoPZ e nao usam Gmsh API,
JSON, Eigen, METIS, LAPACK, MKL, MUMPS nem PyVista.

| | Casos | Comando |
|---|---:|---|
| Benchmark padrao | 18 | `--executar` |
| Sondagem de generalizacao | 11 | `--grupo sondagem --executar` |
| **Total** | **29** | |

(O brief falava em 32; o script tem 18 + 11.) A rubrica e a mesma de `rubrica.md`.

Condicoes da rodada:

- branch `feature/validacao` 8f1fb80, a mesma da rodada 6;
- modelo NVIDIA NIM nemotron-3.5-super, sem cache;
- maquina: i5-7200U, 8 GB de RAM.

## Resultado

| | Nota | Checks |
|---|---:|---:|
| Benchmark (18) | 4.72 | 104/108 |
| Sondagem (11) | 4.59 | 37/37 |
| **Total (29)** | **4.67** | **141/145** |
| Para comparar: integracoes r6 (33) | 4.65 | 133/135 |
| Para comparar: validacao r6 (29 ineditas) | 3.62 | 73/84 |

**Por criterio:**

| Pertinencia | Correcao | Explicacao | Tamanho | Limpeza |
|---:|---:|---:|---:|---:|
| 4.97 | 4.79 | 4.48 | 4.34 | 4.93 |

**Por tipo:**

| Teoria (6) | Snippet (7) | Programa (16) |
|---:|---:|---:|
| 4.58 | 4.64 | 4.72 |

**Programas completos:** os 16 compilaram e 15 executaram. O que nao executou (gmsh_leitura) esta certo; ver abaixo.

Distribuicao das notas: 20 com 5.0, 5 com 4.5, 1 com 4.0, 2 com 3.5 e 1 com 2.5.

## As respostas servem para um aluno do LabMeC?

**Sim, para o que o benchmark cobre.** Um aluno que pede Poisson 2D/3D, elasticidade 2D/3D, Darcy
H1 ou misto (a mao ou com o TPZHDivApproxCreator), malha a mao, refinamento uniforme ou local,
p-refinamento, condensacao, H(div)/H(curl), CG com Jacobi ou erro contra solucao exata recebe:

- um programa que compila e roda;
- organizado no padrao CreateGMesh / CreateCMesh / SolveProblem / PrintResults;
- com 3 a 6 linhas explicando as escolhas que nao sao obvias (solver, BC, tamanho do val2).

O assistente tambem nega com clareza o que nao existe (TPZNavierStokes).

**O que falta:**

1. **Fora do benchmark a nota cai.** Nas 29 perguntas ineditas de validacao (rodada 6), a nota foi 3.62.
   Ali aparecem fatos errados sobre BigNumber, ordem por elemento, condensacao com o creator e matriz
   nao simetrica, e codigo de esqueleto. O 4.67 daqui e o teto em temas bem cobertos, nao a media que
   um aluno vai encontrar.
2. **Nomes de variaveis de pos-processamento.** snippet_vtk pede o campo "Sol" (o certo e
   "Solution") e nada avisa, porque o snippet nao roda.
3. **Excesso de codigo.**
   - A pergunta sobre TPZNavierStokes ganhou um programa de Darcy inteiro.
   - sondagem_hcurl resolve uma projecao quando bastava criar a malha.
   - A explicacao e boa, mas o tamanho e o criterio mais baixo (4.34).
4. **Pequenas liberdades com o enunciado.** Na placa tracionada, engastou topo e base "para tirar o
   modo rigido", o que muda o problema.
5. **Idioma.** Pergunta em portugues recebe resposta em ingles (regra do prompt). Para aluno
   brasileiro, vale decidir se e isso mesmo.

**Piores respostas:**

- snippet_vtk (2.5): campo "Sol".
- sondagem_elast_poisson_ratio (3.5): muda as BCs.
- sondagem_classe_inexistente (3.5): programa nao pedido.
- gmsh_leitura (4.0): o codigo esta certo, quem errou foi o executor.

## Falhas que sao do avaliador, nao do assistente

- **gmsh_leitura:** o programa le o caminho do `.msh` em `argv[1]`. O executor roda sem argumento, o
  programa imprime "Usage" e sai com 1. O pipeline trata isso como erro, gasta mais 2 tentativas
  (139.6 s em vez de ~30 s) e poe o aviso "this code exited with an error" numa resposta correta.
  Conserto possivel: passar um `.msh` de teste ao executor, ou tratar a saida "Usage:" com codigo 1
  como "precisa de argumento".
- **espaco_hdiv, check `nao_usa_continuo`:** falha porque a prosa diz para *nao* usar
  `SetAllCreateFunctionsContinuous`. O check deveria olhar so o codigo (`_codigo_nao_tem`).

## Tempo por resposta (tempo_s, inclui retrieval, LLM, compilacao, execucao e retries)

| Conjunto | Tipo | n | Media | Mediana | p90 | Max | Tentativas |
|---|---|---:|---:|---:|---:|---:|---:|
| **NeoPZ** | teoria | 6 | 30.9 | 33.1 | 39.4 | 43.2 | 1.33 |
| | snippet | 7 | 20.1 | 20.2 | 21.5 | 23.5 | 1.00 |
| | programa | 16 | 49.8 | 33.5 | 87.1 | 139.6 | 1.38 |
| | **todos** | 29 | **38.7** | **31.9** | 67.8 | 139.6 | 1.28 |
| Integracoes r6 | teoria | 18 | 21.1 | 16.7 | 27.3 | 79.4 | 1.28 |
| | snippet | 6 | 36.0 | 25.2 | 43.2 | 88.3 | 1.67 |
| | programa | 9 | 46.4 | 40.1 | 49.1 | 89.3 | 1.11 |
| | **todos** | 33 | **30.7** | **20.9** | 49.1 | 89.3 | 1.30 |
| Validacao r6 | teoria | 16 | 27.6 | 18.0 | 73.3 | 101.2 | 1.44 |
| | snippet | 7 | 25.3 | 17.4 | 28.4 | 55.4 | 1.14 |
| | programa | 6 | 95.6 | 81.1 | 156.8 | 193.6 | 2.00 |
| | **todos** | 29 | **41.1** | **19.6** | 101.2 | 193.6 | 1.48 |

**Leitura dos tempos:**

- **Uma tentativa leva 20 a 35 s.** Um programa que passa de primeira leva ~30 s.
- **O que alonga sao os retries.** Cada um custa 25 a 50 s, porque a partir da 2a tentativa o
  thinking e ligado. Nas ineditas, os programas precisaram em media de 2 tentativas (mediana 81 s).
  No NeoPZ do benchmark, 1.38.
- **O tempo nao depende de a pergunta ser NeoPZ ou integracao.** Depende de quantas tentativas ela
  precisa, e isso segue a cobertura da wiki.
- **A teoria do NeoPZ e mais lenta que a das integracoes** (31 s contra 21 s) porque as perguntas de
  "explicar" daqui trazem codigo, que e compilado: compilacao e execucao entram no tempo.
- **Media por resposta no NeoPZ, por fase:** retrieval 11.8 s, LLM 14.9 s, compilacao 4.0 s,
  execucao 7.0 s.
  - O retrieval e o reranker rodam na CPU (i5-7200U) e respondem por ~30% do tempo.
  - E o segundo maior custo, e o unico que nao depende da API.

Notas por resposta, tipo e tempo em `avaliacao_neopz_benchmark.json`; respostas e diagnosticos em
`rodada6_neopz_benchmark.json`. Nenhum codigo foi alterado.
