# Avaliacao das respostas da rodada 6

Mede a correcao dos padroes 1 e 2 da rodada 5 (commit 0d23ff9):

- system prompt que nao recusa por falta de declaracao no contexto;
- limpeza da frase "provided declarations";
- aviso quando a ultima tentativa nao compila ou cai.

Mesmo modelo (NVIDIA NIM nemotron-3.5-super), sem cache, `--conjunto todos --executar`, wiki inalterada.
Mesma rubrica e mesmo avaliador da rodada 5. A reserva nao foi rodada.

A primeira execucao parou no caso 6 com `PermissionError` ao apagar o `programa.exe` temporario
(o Windows travou o arquivo, provavelmente o antivirus). Rodei de novo sem mudar nada e ela foi ate o fim.

## Resultado

| | Geral | Pertinencia | Correcao | Explicacao | Tamanho | Limpeza | Checks |
|---|---:|---:|---:|---:|---:|---:|---:|
| Antigas r5 | 4.61 | 4.97 | 4.64 | 4.82 | 4.48 | 4.82 | 134/135 |
| Antigas r6 | **4.65** | 4.97 | 4.64 | 4.85 | 4.42 | 4.88 | 133/135 |
| Novas r5 | 3.83 | 4.72 | 3.76 | 3.97 | 4.38 | 4.52 | 73/84 |
| **Novas r6** | **3.62** | 4.69 | 3.55 | 4.03 | 4.31 | 4.69 | 73/84 |

**Leitura.** As antigas ficaram estaveis. Nas novas, a limpeza subiu (4.52 -> 4.69): as recusas sumiram.
Mas a correcao caiu (3.76 -> 3.55), e a nota geral foi de 3.83 para 3.62.

Das 29 novas, 4 subiram, 10 cairam e 15 ficaram iguais. Parte das quedas e variacao do modelo entre
execucoes: v_hp, v_bignumber e v_bignumber_codigo erraram fatos que acertaram na r5, em temas que a
mudanca nao toca. Com uma rodada so, nao da para separar o ruido do efeito.

## As 4 perguntas da coordenacao

**(a) Recusas por falta de declaracao: 4 -> 0.**

- Nenhuma resposta recusa mais.
- Vazamento de fonte interna: 5 casos na r5 (4 novas + t_erros_poisson); na r6 sobram 3.
  - v_solucao_no_ponto: "Locate is not part of the visible TPZGeoMesh API". A limpeza nao pega "visible ... API".
  - v_vtk_por_passo: "see the complete recipe above".
  - material_multifisico: "the verified multiphysics recipe", ja vinha da r5.

**O efeito colateral e o achado principal.** A recusa virou esqueleto que compila e nao faz nada:

- v_funcao_solucao_ponto: `LocateElement` devolve `nullptr` e as chamadas estao comentadas, entao a funcao sempre devolve 0.
- v_solucao_no_ponto: o teste do elemento esta comentado, entao o laco nunca acha o ponto.
- v_conveccao_difusao: o `Contribute` faz `STATE dphi_i = 0.`. O programa compila e roda, mas a matriz e nula.
- v_condensacao: `SetHybridType(/* ... */) // TODO`.

Uma recusa honesta e trocada por codigo que parece pronto. O aviso nao pega esses casos, porque compilam e
rodam. A regra 6 nova ("never leave a requested step unimplemented") pede o passo, mas o modelo, sem saber
a API, poe um placeholder.

Onde o modelo sabia a API, a mudanca funcionou:

- v_ordem_por_elemento (3.5 -> 4.5): PRefine e o centro pelos nos.
- v_malha_1d agora usa `FindElement` + `Solution(qsi, ...)` certos.

**(b) Respostas quebradas trazem o aviso: 2 de 2.** t_logger (nao compila) e v_malha_1d (cai ao rodar)
terminam com "Warning: this code ... Treat it as a draft". Na r5 eram 5 quebradas. Na r6 v_neumann_puro e
v_nao_simetrico compilam: o primeiro trocou o programa por um trecho, o segundo passou o ponteiro.
t_memoria_tempo ficou inconclusivo.

**(c) Metodos inventados: sem aumento.**

- Nomes nao encontrados durante as tentativas: 5 casos na r6 contra 5 na r5.
  - Novos: `TPZReactionDiffusionMat`, `TPZGeoMeshTools::UniformRefinement`, `TPZInterpolatedElement::NodeIndex`.
  - Repetidos: `TPZSkylineNSymMatrix` e `SetConvection`.
- Nenhum nome inventado chegou a resposta final.
- Os erros novos sao de outro tipo: metodos reais usados no lugar errado (SetPreferredOrder em vez de
  PRefine) e negacoes falsas ("there is no public setter" para o BigNumber).

**(d) Medias:** antigas 4.61 -> **4.65**, novas 3.83 -> **3.62**.

## Piores respostas novas

| Caso | r5 | r6 | Problema |
|---|---:|---:|---|
| v_funcao_solucao_ponto | 2.5 | 1.5 | esqueleto que sempre devolve 0 |
| v_solucao_no_ponto | 1.5 | 2.0 | busca comentada, TODO, vaza "visible API" |
| v_malha_1d | 1.5 | 2.0 | ainda cai (ENoType em 1D), agora com aviso |
| v_conveccao_difusao | 2.0 | 2.0 | material proprio com Contribute zerado |
| v_bignumber_codigo | 4.5 | 2.5 | "no public setter", mas SetBigNumber existe |
| v_hp | 4.5 | 2.5 | SetPreferredOrder em vez de PRefine |
| v_bignumber, v_condensacao, v_nao_simetrico | | 2.5 | ver o .json |

## Padroes para a proxima mudanca (gerais, sem mirar pergunta)

1. **Placeholder silencioso.** Detectar no validador codigo de stub e tratar como falha que gasta tentativa:
   - funcao que so devolve `nullptr` ou `0`;
   - chamada da API comentada;
   - `// TODO`;
   - variaveis de shape inicializadas com 0.

   Se a ultima tentativa ainda tiver stub, por o mesmo aviso. No prompt, pedir que um passo incerto seja
   escrito com a melhor chamada real e sinalizado em prosa, nunca comentado.
2. **Limpeza:** incluir "visible ... API" e "recipe above" nos padroes de vazamento.
3. **Ruido entre execucoes:** a mudanca de -0.2 nas novas e do tamanho da variacao do modelo. Antes de
   aceitar ou rejeitar uma mudanca so pela nota, vale rodar as 29 duas ou tres vezes, ou fixar a temperatura.

Nenhum codigo, receita, card ou regra foi alterado nesta rodada. Notas por resposta em
`avaliacao_rodada6.json`; respostas em `rodada6_integracoes.json` e `rodada6_validacao.json`.
