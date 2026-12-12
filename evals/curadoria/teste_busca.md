# Teste da busca: lingua, K e reranker

`evals/eval_busca.py` roda so a busca, sem LLM, nas 60 perguntas do gabarito (antigas + validacao; a reserva
fica de fora) e confere se os 99 fatos necessarios chegam ao contexto. A busca e exata e deterministica, entao
cada linha abaixo e uma medida, nao uma amostra.

So 6 das 60 perguntas sao originalmente em portugues. Para medir o efeito da lingua, `evals/traducoes_busca.json`
traz as 60 escritas a mao nas duas linguas:

- `--idioma pt` e "todo mundo escreve em portugues";
- `--idioma en` e "a consulta foi traduzida para ingles";
- `--traduzir` passa cada pergunta pelo tradutor de verdade (`pipeline/traducao.py`, uma chamada ao LLM em modo rapido).

## Gabarito

Conferi os fatos contra o fonte do NeoPZ. So um estava estreito demais:

- `v_malha_1d` exigia `TPZGeoLinear`, mas `TPZGeoMeshTools::CreateGeoMesh1D` (que existe) tambem e resposta certa.
  Passou a aceitar os dois.

Os demais estao certos.

## Resultado

Reranker atual (`ms-marco-MiniLM-L-6-v2`), K = 4/4/3, salvo indicacao. O tempo e a mediana por consulta, no CPU
desta maquina.

| Variacao | Fatos | Pt | En | Casos completos | Contexto (tokens) | Tempo |
|---|---:|---:|---:|---:|---:|---:|
| Base (perguntas como estao) | 92/99 | 4/10 | 88/89 | 54/60 | 6.8 mil | 10.0 s |
| K 8/6/5 | 92/99 | 4/10 | 88/89 | 54/60 | 10.0 mil | 22.0 s |
| K 12/8/6 | 93/99 | 5/10 | 88/89 | 55/60 | 11.7 mil | 28.0 s |
| Sem cortes de score | 95/99 | 7/10 | 88/89 | 56/60 | 8.8 mil | 12.1 s |
| Todas em portugues | 74/99 | 74/99 | — | 42/60 | 4.0 mil | 10.2 s |
| Todas em portugues, sem cortes | 89/99 | 89/99 | — | 51/60 | 9.2 mil | 10.4 s |
| Todas em ingles (traducao a mao) | 98/99 | — | 98/99 | 59/60 | 7.1 mil | 10.1 s |
| Todas em ingles, sem cortes | 98/99 | — | 98/99 | 59/60 | 8.7 mil | 10.6 s |
| **Todas em portugues + tradutor do pipeline** | **98/99** | **98/99** | — | **59/60** | 7.2 mil | 11.3 s |
| **Perguntas como estao + tradutor do pipeline** | **98/99** | **10/10** | 88/89 | **59/60** | 7.1 mil | 10.6 s |

Rerankers multilingues (sem cortes, em logits; so nas 6 perguntas originais em portugues, porque o v2-m3 levou
mais de 45 min sem terminar as 60):

| Rota | Fatos nas 6 perguntas em portugues | Tempo por consulta |
|---|---:|---:|
| ms-marco, com cortes (hoje) | 4/10 | ~10 s |
| ms-marco, sem cortes | 7/10 | ~12 s |
| (a) trocar para `BAAI/bge-reranker-base` | 8/10 | 85 s |
| (a) trocar para `BAAI/bge-reranker-v2-m3` | 7/10 | 291 s |
| (b) traduzir, ms-marco | **10/10** | ~11 s |
| (c) traduzir + bge | nao medido | — |

A rota (c) nao foi medida porque nao tem como ganhar: a (b) sozinha ja acha 10/10, e o bge custa de 8 a 30 vezes
o tempo da busca.

## Por que os fatos se perdem

| Variacao | Cortado no rerank | Nao recuperado | Fora do indice |
|---|---:|---:|---:|
| Base | 6 | 1 | 0 |
| Todas em portugues | 23 | 2 | 0 |
| Tradutor do pipeline | 1 | 0 | 0 |

Nenhum fato do gabarito esta fora do indice: o conhecimento existe, o que falha e o reranker em portugues. O unico
que sobra com a traducao e `CreateGeoMesh1D`/`TPZGeoLinear` em `v_malha_1d`, que fica abaixo do K.

## Decisao

1. **Traduzir a consulta da busca** (`pipeline/traducao.py`, rota b). Custa uma chamada curta ao LLM so para perguntas
   em portugues: mediana de 10.6 para 11.3 s por consulta.
2. **Cortes de score mantidos** para consultas em ingles: sem eles os fatos sao os mesmos (98/99) e o contexto
   cresce 23% (7.1 para 8.7 mil tokens). Se a traducao falhar e a consulta continuar em portugues, a busca roda
   **sem** os cortes: 89/99 em vez de 74/99.
3. **K sem mudanca**: aumentar o K nao traz fatos e dobra o tempo.
4. **Reranker sem mudanca**: os bge sao multilingues, mas no CPU ficam lentos demais e nao acham mais que a traducao.

## Como reproduzir

```
PYTHONUTF8=1 uv run evals/eval_busca.py --rotulo base -v
PYTHONUTF8=1 uv run evals/eval_busca.py --idioma pt --rotulo pt
PYTHONUTF8=1 uv run --env-file .env evals/eval_busca.py --idioma pt --traduzir --rotulo trad_pt
PYTHONUTF8=1 uv run evals/eval_busca.py --reranker BAAI/bge-reranker-v2-m3 --sem-corte \
    --casos v_tipos_bc,v_solucao_no_ponto,v_nao_simetrico,v_neumann_puro,v_conveccao_difusao,v_dominio_l
```
