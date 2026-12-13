# Suposicoes explicitas em pedidos vagos de simulacao

Data: 2026-12-13. Modelo: Fast. O professor notou que, num pedido de simulacao de Darcy sem os
dados fisicos, o assistente inventou os valores em silencio.

## O que a resposta deve fazer

Quando a pergunta pede um programa de simulacao e nao da o dominio, os coeficientes, a fonte ou
o contorno de cada lado, a resposta:

1. abre com uma secao curta **Assumptions**, uma linha por valor assumido e o que ele significa
   fisicamente;
2. concentra esses valores em constantes nomeadas logo depois do enum de materiais (dominio,
   divisoes, p, K, fonte, tipo e valor do contorno de cada lado bottom/right/top/left);
3. termina com uma pergunta curta listando os dados que o usuario deve mandar.

Se a pergunta ja traz os valores, ou se e teoria ou um trecho curto, nada muda.

## Versao 1 (descartada): regra no prompt fixo

A regra foi primeiro escrita no `system_prompt.txt`. Nos 4 pedidos vagos ela funcionou: 4 de 4
abriram com a secao, contra 0 de 3 antes. Mas o Fast passou a aplicar a regra em todo programa
completo:

- os 9 programas antigos de integracao (Gmsh, Eigen, LAPACK, refinamento...) passaram a vir 9 de 9
  com "Assumptions" e com o pedido de dados no fim;
- a reserva teve o mesmo efeito (`r_poisson_retangulo` lista como suposicao os valores que a
  propria pergunta deu);
- uma frase restringindo a regra a programas cujo assunto e o problema fisico nao resolveu: 8 de 9
  continuaram com a secao, e o pedido de Darcy **com** todos os dados passou a listar suposicoes.

Notas dos 9 programas com a versao 1: 4.61, contra 4.72 na ultima rodada. Todos compilam e rodam;
a queda vem de frases de duvida e de uma suposicao contraditoria (Dirichlet homogeneo com solucao
exata nao nula no contorno). Respostas: `programas_antigos_suposicoes_v1_respostas.json`.

## Versao 2: a instrucao entra so no pedido vago

`pipeline/suposicoes.py` decide pela pergunta, de forma deterministica, se ela e um pedido vago de
simulacao. Os criterios sao quatro:

- fala de um problema fisico (Darcy, viga, calor, elasticidade, Poisson...);
- pede codigo;
- nao e sobre uma tecnica (Gmsh, JSON, solver, refinamento, convergencia, material proprio...);
- nao traz valores numericos.

So nesse caso `_montar_prompt` acrescenta a instrucao (`INSTRUCAO_SUPOSICOES`). O prompt fixo
voltou a ser o de antes.

Das perguntas dos conjuntos de avaliacao, so as 4 vagas disparam a instrucao. Nenhuma das 33
antigas de integracao, das 30 da reserva, das 10 do uso real e das 10 ineditas dispara. Para
essas perguntas o prompt e o mesmo de antes, entao elas nao mudam por construcao.

A checagem `faltam_suposicoes` marca o resultado (`faltam_suposicoes=True` e aviso no log) sem
forcar nova tentativa. O eval ganhou dois checks em todo programa completo:

- `suposicoes`: a secao existe quando a pergunta e vaga;
- `sem_suposicoes_extras`: a secao nao aparece quando a pergunta nao e vaga.

| Caso | Antes | Versao 2 |
|---|---|---|
| s_darcy_h1_vago ("escreva um codigo de fluxo de Darcy em H1") | sem secao, valores no meio do codigo | secao + constantes + pergunta; roda |
| s_viga_engastada ("simulate a cantilever beam") | sem resposta (degenerou) | secao + constantes + pergunta; nao compila (`SetYoungModulus` inventado) |
| s_calor_placa ("faz um programa que calcula a temperatura numa placa aquecida") | sem secao; nao compila | secao + constantes + pergunta; nao compila |
| s_darcy_misto_vago | sem secao | secao + constantes + pergunta; roda |
| s_darcy_com_dados (todos os valores na pergunta) | sem secao | sem secao, sem pergunta; roda |

A viga e a placa nao compilam nas duas versoes: a falha e de API, nao da secao.

## O exemplo do Darcy, antes e depois

**Antes.** O programa compila e roda, mas escolhe tudo em silencio:

- K = 1 e fonte f = 1 dentro de `CreateCMesh`;
- pressao zero nos quatro lados (`matIds = {EDomain, EBC, EBC, EBC, EBC}`);
- 8x8 triangulos.

Nada disso aparece no texto. A explicacao final so descreve as funcoes.

**Depois** (versao 2 com a regra de contorno, `suposicoes_depois_ordem_respostas.json`):

```
**Assumptions**
- Domain: unit square [0,1]x[0,1] in 2D; a homogeneous porous medium patch.
- K = 1: homogeneous, isotropic permeability (unit mobility).
- f = 1: constant volumetric source term (unit injection rate per unit volume).
- p = 2: quadratic polynomial order for the pressure approximation.
- Mesh: 8x8 triangular divisions of the unit square.
- Left boundary (x = 0): Dirichlet, pressure p = 1 (fixed high-pressure inlet).
- Right boundary (x = 1): Dirichlet, pressure p = 0 (fixed low-pressure outlet).
- Bottom boundary (y = 0): Neumann, zero normal flux (impermeable wall).
- Top boundary (y = 1): Neumann, zero normal flux (impermeable wall).
```

```cpp
enum EMatid { ENone, EDomain, EBottom, ERight, ETop, ELeft };

constexpr int    nDivs{8};          // divisions per side
constexpr int    pOrder{2};         // polynomial order of the pressure space
constexpr REAL   permeability{1.};  // homogeneous isotropic permeability K
constexpr REAL   sourceTerm{1.};    // constant volumetric source f
constexpr REAL   pressureLeft{1.};  // Dirichlet pressure on left (x = xMin)
constexpr REAL   pressureRight{0.}; // Dirichlet pressure on right (x = xMax)
constexpr REAL   fluxBottom{0.};    // Neumann normal flux on bottom (y = yMin)
constexpr REAL   fluxTop{0.};       // Neumann normal flux on top (y = yMax)
```

A resposta termina com: "Please send your actual domain geometry and dimensions, the permeability
value or field, the source term, and the type and value of the condition you want on each
physical boundary (Dirichlet pressure or Neumann flux)."

Na primeira execucao da versao 2, essa resposta tinha os contornos na ordem errada (`{EDomain,
EBCLeft, EBCRight, EBCBottom, EBCTop}`: a pressao da esquerda caia embaixo). A regra semantica
nova da ordem do `CreateGeoMeshOnGrid` (ver `avaliacao_uso_real_2.md`) pega isso. A tentativa 2
saiu na ordem certa.

## Arquivos

- `suposicoes_antes_respostas.json`: prompt original
- `suposicoes_depois_respostas.json`: versao 2
- `suposicoes_depois_ordem_respostas.json`: versao 2 com a regra de contorno (Darcy H1 e misto)
- `programas_antigos_suposicoes_v1_respostas.json`: os 9 programas antigos com a versao 1
- Casos: `evals/casos_suposicoes.py` (`--conjunto suposicoes`)
