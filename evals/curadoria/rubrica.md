# Rubrica de curadoria das respostas

Os checks do eval medem se a resposta esta **correta** (usa a API certa, compila,
roda). A rubrica mede se ela e **boa para quem le**: um aluno do LabMeC copiaria,
entenderia e ficaria satisfeito?

Cada resposta recebe uma nota de 1 a 5 em cinco criterios e uma nota geral
(julgamento, nao media: um erro grave de correcao derruba a geral).

| Criterio | 5 | 3 | 1 |
|---|---|---|---|
| **Pertinencia** — responde exatamente o que foi perguntado | responde tudo, nada fora do escopo | responde em parte ou desvia | responde outra coisa |
| **Correcao** — API NeoPZ real, codigo compila, fisica/numerica certa | nada a corrigir | erro pequeno (variavel indefinida, nome trocado) | nao compila ou ensina algo errado |
| **Explicacao** — diz o porque, nao so o como | porque + armadilhas | so o como, ou so codigo sem prosa | confusa ou ausente quando necessaria |
| **Tamanho/foco** — proporcional a pergunta | enxuta | sobra contexto ou repete blocos | enorme e sem foco, ou curta demais |
| **Limpeza** — sem texto interno do pipeline | limpa | cita fontes internas ("recipe", "API card", "documentation", "Common mistakes") | texto de retry ("The flagged issue", "Fixes applied"), TODO, classe inventada, artefato |

## Regras praticas

- Programa completo deve terminar com 3–6 linhas dizendo o que cada parte faz
  (o caso `gmsh_em_memoria` e o modelo).
- Programa que le arquivo de entrada deve mostrar um exemplo do arquivo.
- A resposta nunca cita as fontes pelo nome interno; ela afirma o fato.
- Snippet pode supor `cmesh`/`an` ja criados, mas nao deve usar variaveis que
  o leitor nao tem como adivinhar (`exact`, `log`).

## Arquivos

- `avaliacao_rodada3.json` — notas por resposta (criterios, nota geral, comentario).
- `avaliacao_rodada3.md` — resumo, padroes encontrados e acoes sugeridas.
- `rodada3_teoria.json`, `rodada3_codigo.json` — as respostas avaliadas.
