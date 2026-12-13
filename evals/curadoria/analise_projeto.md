# Analise do projeto: o que mais melhora o funcionamento

Base: as 92 perguntas do eval (33 antigas, 29 de validacao, 30 de reserva), as notas das rodadas 7 e 8, os logs de
contexto de cada pergunta e a configuracao em `pipeline/config.py`.

## 1. Perguntas em portugues chegam sem contexto (maior alavanca)

Os dois estagios da busca so entendem ingles:

- o embedding e `BAAI/bge-base-en-v1.5`;
- o reranker e `cross-encoder/ms-marco-MiniLM-L-6-v2`.

Com uma pergunta em portugues, o reranker da nota baixa para todos os documentos, e os cortes
(`RERANK_MIN_*`) descartam tudo: o log mostra "24 headers descartados... 24 exemplos descartados... 18 wiki descartados".

| Grupo | Perguntas | Nota r7 | Nota r8 | Pontos perdidos na r8 (5 - nota) |
|---|---:|---:|---:|---:|
| Ingles | 72 (78%) | 4.49 | 4.49 | 36.8 (54%) |
| Portugues com algum contexto | 13 | 3.54 | 3.75 | 16.2 |
| Portugues com contexto VAZIO | 7 | 2.54 | 2.82 | 15.2 |
| **Portugues (total)** | **20 (22%)** | **3.19** | **3.42** | **31.5 (46%)** |

(Lingua pelo detector de `pipeline/traducao.py`. A primeira versao desta analise usava um detector
mais frouxo, que contava 4 perguntas em ingles como portugues: 24 perguntas e 54% dos pontos.)

Um quinto das perguntas gera quase metade dos pontos perdidos. Nas 7 com contexto vazio, o modelo responde de
memoria e inventa API:

- r_integral_solucao
- r_imprimir_rigidez
- r_threads
- r_trap_abaqus
- r_diretos_comparacao
- v_solucao_no_ponto
- v_nao_simetrico

O caso r_trap_abaqus mostra bem: com contexto vazio, uma execucao manda usar Gmsh (5.0) e a outra inventa um formato
".gmesh" (1.5).

**Proposta.** Traduzir a pergunta para ingles so para a busca (a resposta continua na lingua do usuario) e
recalibrar os cortes. Ha tres formas:

- uma chamada curta ao LLM;
- um modelo local de traducao;
- trocar embedding e reranker por versoes multilingues (`bge-m3` / `bge-reranker-v2-m3`), o que exige reindexar.

A traducao resolve os dois estagios de uma vez e nao mexe no indice.

**Como medir sem gastar API.** O `evals/eval_busca.py` mede os fatos encontrados no contexto, de forma
deterministica. Se as perguntas em portugues chegarem perto do ingles (4.5), o eval inteiro sobe cerca de 0.2.

## 2. Robustez da geracao (barato, evita os piores casos)

- **Saida degenerada.** r_viga_gravidade gerou 400 KB repetindo 4 `#include`, e essa resposta foi entregue como a
  "melhor". Faltam um `max_tokens` na chamada e um detector de repeticao que marque a tentativa como falha.
- **Falso positivo do aviso.** A checagem de includes avisou "wrong headers" sobre um bloco `bash` (r_erro_link).
- **Frase de duvida.** "I am not sure whether..." aparece em 15 de 122 respostas, as vezes sobre fatos que o indice
  confirma. Deve sair quando o nome ja foi validado.
- **Prazo de parede no thinking.** Ja corrigido (e2c2174), mas ainda nao medido.

## 3. O laco de tentativas custa caro e resgata pouco

Nas 276 respostas das rodadas 7 e 8:

- 79 (29%) passaram por nova tentativa, e elas consomem **74% do tempo total**;
- so 31 delas (39%) terminam com todas as verificacoes OK;
- quando o erro e de conhecimento (API que nao existe), as tentativas com thinking repetem o erro com outras palavras.

**Proposta.**

- Na nova tentativa, mandar ao modelo os trechos do indice para os nomes que falharam (header e assinatura reais),
  nao so a mensagem do compilador.
- Para perguntas de teoria, uma unica nova tentativa basta.

## 4. Conhecimento: cards e receitas em massa (depois do item 1)

Entre as perguntas em ingles, que recebem contexto, os erros que sobram sao de fato:

- sinal da condicao de Neumann;
- ELDLt num sistema nao simetrico;
- `Locate`/`FindCompEl` inventados;
- area pelo laco nos nos em vez de `gel->Volume()`;
- solvers diretos tratados como inexistentes.

Cards ricos por classe (doxygen + uso real nos exemplos do NeoPZ) e receitas compiladas atacam exatamente isso.

**Duas ressalvas.**

- Sem o item 1, os cards novos tambem nao chegam as perguntas em portugues.
- Mais 150 a 200 documentos aumentam o ruido da busca. Cada lote deve ser medido no `eval_busca`, e na reserva so
  depois, para nao contamina-la.

## 5. A medicao tem ruido alto

Entre duas execucoes do mesmo codigo, a nota media da reserva varia cerca de 0.05 a 0.1. Pergunta a pergunta, muda
2 pontos ou mais em 5 de 30 casos. Diferencas menores que 0.1 entre rodadas nao sao sinal.

O `eval_busca` (sem LLM) e as verificacoes automaticas dao retorno exato e rapido. As rodadas completas com nota
devem ficar para confirmar mudancas grandes.

## Ordem recomendada

| # | Item | Esforco | Ganho esperado |
|---|---|---|---|
| 1 | Busca bilingue (traduzir a consulta) + recalibrar cortes, medido no `eval_busca` | 1 dia | +0.2 a +0.3 no eval; acaba com o contexto vazio |
| 2 | `max_tokens` + detector de repeticao + aviso so para blocos C++ | horas | elimina as notas 1.0 e o aviso falso |
| 3 | Teste de K e rerankers (pedido do coordenador) | horas, sem API | escolhe a configuracao da busca |
| 4 | Cards ricos em massa, por lotes medidos | dias | correcao tecnica nas perguntas de API |
| 5 | Nova tentativa com trechos reais do indice | 1 dia | menos tempo perdido e mais resgates |
| 6 | Comparacao de modelos | horas de API | so faz sentido com a busca ja corrigida |
