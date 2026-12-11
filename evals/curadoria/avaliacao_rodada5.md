# Avaliacao das respostas da rodada 5

Primeira rodada com perguntas que o assistente nunca viu. Branch
`feature/validacao` (8140447, que ja inclui a PR #2), wiki reindexada, modelo
NVIDIA NIM nemotron-3.5-super, sem cache, `--conjunto todos --executar`.

- **33 antigas** (`eval_integracoes.py`): guiaram as correcoes das rodadas 1-4,
  servem para ver regressao.
- **29 novas** (`casos_validacao.py`): nunca usadas no ajuste. **E a nota que vale.**

Mesma rubrica (`rubrica.md`), mesmo avaliador e mesmo criterio das rodadas 3 e 4.

## Resultado

| | Geral | Pertinencia | Correcao | Explicacao | Tamanho | Limpeza | Checks |
|---|---:|---:|---:|---:|---:|---:|---:|
| Antigas r4 | 4.53 | 4.85 | 4.42 | 4.64 | 4.61 | 4.97 | 131/135 |
| Antigas r5 | **4.61** | 4.97 | 4.64 | 4.82 | 4.48 | 4.82 | 134/135 |
| **Novas r5** | **3.83** | 4.72 | 3.76 | 3.97 | 4.38 | 4.52 | 73/84 |

Distribuicao das novas: 5.0 (7) · 4.5 (8) · 4.0 (2) · 3.5 (4) · 3.0 (2) ·
2.5 (2) · 2.0 (2) · 1.5 (2). Nas antigas: 18 notas 5.0 e nenhuma abaixo de 3.0.

**Leitura:** a distancia de 0.8 ponto entre as antigas (4.61) e as novas (3.83)
e o tamanho do ajuste as 33 perguntas. Nas novas, o assistente acerta bem o
que tem receita ou card (CreateBC, VTK, elasticidade, Darcy misto, CG), e erra
onde nao tem: busca de ponto, matriz nao simetrica, condensacao com o creator,
ordem de integracao, malha 1D.

## Antigas: o que mudou desde a r4

- Subiu: **autovalores_lapack 1.5 -> 4.5** (compila e roda pela primeira vez),
  **t_eigen_no_neopz 2.5 -> 5.0**, gmsh_em_memoria e eigen_esparso -> 5.0.
- Caiu: **pyvista_vtk 4.5 -> 3.0** (diz que os campos vao em cell_data; vao em
  POINT_DATA), **solver_mkl_mumps 4.5 -> 3.5** (Pardiso/MUMPS sem a matriz
  estrutural esparsa, fallback sem skyline), t_erros_poisson 4.5 -> 4.0 (vaza
  "documented in the material's API card").
- **t_logger continua 3.0**, agora com outro erro: acerta o include fora do
  `#ifdef`, mas afirma que `TPZLogger` existe em todo build.

## Piores respostas novas

| Caso | Nota | Problema |
|---|---:|---|
| v_solucao_no_ponto | 1.5 | recusa: "the provided class declarations do not include..." (FindElement existe) |
| v_malha_1d | 1.5 | cai na execucao: CreateGeoMeshOnGrid com ENoType em 1D |
| v_neumann_puro | 2.0 | diagnostico certo, programa nao compila e inventa arquivo de entrada |
| v_conveccao_difusao | 2.0 | nao resolve o pedido, se contradiz e vaza "visible declaration" |
| v_nao_simetrico | 2.5 | TPZBandStructMatrix sem `<STATE>`, nao compila |
| v_funcao_solucao_ponto | 2.5 | diz que nao ha busca geometrica e vaza a fonte |

## Padroes gerais (o que consertar, sem mirar pergunta)

1. **Recusa por "falta de declaracao no contexto"** (4 das 29: solucao_no_ponto,
   funcao_solucao_ponto, ordem_por_elemento, conveccao_difusao). Quando o
   retrieval nao traz o header de uma classe basica (TPZGeoMesh::FindElement,
   TPZCompEl::Reference), o modelo recusa e ainda cita "the provided
   declarations". E o maior ganho possivel: (a) o prompt deve pedir resposta com
   a API que conhece e um aviso, nunca recusa; (b) `limpeza.py` deve pegar
   "provided/visible (class) declarations"; (c) o retrieval deveria trazer o
   header das classes centrais (TPZGeoMesh, TPZCompMesh, TPZCompEl, TPZGeoEl)
   quando a pergunta fala de elemento/ponto/malha.
2. **Codigo quebrado entregue sem aviso depois de esgotar as tentativas**
   (v_neumann_puro, v_nao_simetrico, v_malha_1d, t_memoria_tempo, t_logger).
   Quando a ultima tentativa nao compila ou cai, a resposta deveria dizer isso
   ao usuario em vez de parecer pronta.
3. **Temas sem receita ou card** geram fatos errados com boa redacao: tipos de BC
   do TPZMatPoisson (Robin), quem impoe a penalidade, materiais no
   TPZHDivApproxCreator (vao no creator, antes do CreateApproximationSpace),
   ordem de integracao (2o argumento do SetForcingFunction), matriz nao
   simetrica (TPZSkylineNSymStructMatrix / TPZSpStructMatrix), malha 1D
   (CreateGeoMesh1D). Cobertura de wiki, nao regra.
4. **Secao "Example input file" fora de hora** (gmsh_api, v_neumann_puro): a
   regra do prompt "se o programa le arquivo, mostre um exemplo" esta gerando a
   secao em programas que nao leem nada, e num caso um arquivo inventado.
5. Nome de classe errado em prosa volta de vez em quando
   (TPZSkylineNSymMatrix no lugar de TPZSkylNSymMatrix).

## Sobre os conjuntos

Nenhuma receita, card, regra ou entrada do mapa de intencao foi alterada por
causa destas respostas. Se algum padrao acima for corrigido olhando um caso
especifico daqui, esse caso deixa de valer como validacao. Para a proxima
medicao independente ha `casos_reserva.py` (30 perguntas ineditas, nunca
rodadas): `uv run evals/eval_integracoes.py --conjunto reserva --executar`.

Notas e comentarios por resposta em `avaliacao_rodada5.json`; respostas em
`rodada5_integracoes.json` e `rodada5_validacao.json`.
