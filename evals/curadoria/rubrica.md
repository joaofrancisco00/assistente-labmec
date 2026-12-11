# Rubrica de curadoria das respostas do assistente

Os checks do eval medem se a resposta usa as APIs certas e se o código
compila e roda. Esta rubrica mede a outra metade: se um aluno do LabMeC
ficaria satisfeito com a resposta. Ela é usada na curadoria humana e, depois
de calibrado, pelo juiz automático (`--julgar`).

Cada critério recebe nota de 1 a 5. A nota final é a média, mas um 1 em
**Correção** ou **Limpeza** reprova a resposta, qualquer que seja a média.

## Critérios

### 1. Correção técnica
A resposta está certa sobre o NeoPZ: classes, métodos, assinaturas, opções de
build, física e numérica.
- **5** tudo correto; nada que precise ser desfeito.
- **3** um erro pequeno que o usuário corrige sozinho (um include, um nome).
- **1** erro que leva o usuário ao caminho errado (classe inexistente usada
  como se existisse, solver inadequado, afirmação falsa sobre a biblioteca).

### 2. Responde à pergunta
Atende exatamente o que foi pedido, no formato pedido (explicação, trecho,
programa completo).
- **5** responde direto, nas primeiras linhas, e cobre tudo que foi perguntado.
- **3** responde, mas desvia ou deixa uma parte da pergunta sem resposta.
- **1** responde outra coisa ou genericamente.

### 3. Explica o porquê
Além do "como", diz o motivo das escolhas que não são óbvias (por que ELDLt e
não ECholesky, por que guardar com `PZ_USING_*`, por que pré-dimensionar o
vetor de erros).
- **5** cada escolha não óbvia tem uma frase de justificativa.
- **3** justifica só parte.
- **1** só código ou só passos, sem nenhum porquê.

### 4. Código no padrão LabMeC
Só quando há código. Completo para o que foi pedido (includes, `main`, BCs,
solver, pós-processamento), idiomático (`TPZManVector`, `TPZFNMatrix`,
`TPZVTKGenerator`, guardas `PZ_USING_*`) e comentado onde ajuda.
- **5** compila como está e parece escrito por alguém do laboratório.
- **3** funciona, mas tem partes faltando ou estilo estranho ao NeoPZ.
- **1** pseudo-código, placeholders, ou API de outra biblioteca.
- **n/a** quando a pergunta não pede código.

### 5. Tamanho e organização
Proporcional à pergunta, com estrutura que facilita a leitura (resposta
primeiro, depois detalhes; listas curtas; código num bloco só).
- **5** nada a cortar e nada faltando; dá para ler de uma vez.
- **3** enrolação ou repetição em partes, ou receita inteira colada para uma
  pergunta curta.
- **1** muito longa ou desorganizada a ponto de esconder a resposta.

### 6. Limpeza (sem vazamento do pipeline)
Nada do funcionamento interno aparece para o usuário: "flagged issues",
"previous code", "the context provided", "verified API pattern", menção a
tentativas ou correções; nem classes inventadas citadas como se existissem.
- **5** limpa.
- **3** um resquício pequeno (ex.: "as shown in the context").
- **1** texto de retry ou de instrução interna exposto.

### 7. Honestidade sobre limites
Diz quando algo depende de uma opção de build (USING_LAPACK, USING_MKL…), quando
uma classe não existe, ou quando não tem certeza, em vez de inventar.
- **5** limites ditos claramente e com a alternativa.
- **3** menciona o limite, sem alternativa.
- **1** inventa para não admitir o limite.

## Como anotar

Para cada resposta: as notas, um comentário curto do que faltou ou sobrou e,
quando a resposta for ruim (média < 3,5 ou um 1 reprovador), uma **resposta
ideal** curta ou os pontos que ela deveria ter. As respostas com média ≥ 4,5
viram respostas de ouro: referência do juiz e candidatas a exemplo no prompt.

O arquivo de notas (`notas.json`) tem, por resposta:

```json
{"caso": "t_datavec_hdiv", "rodada": "rodada3_teoria",
 "notas": {"correcao": 4, "responde": 5, "porque": 3, "codigo": null,
           "tamanho": 4, "limpeza": 5, "limites": 5},
 "comentario": "...", "resposta_ideal": "...", "ouro": false}
```
