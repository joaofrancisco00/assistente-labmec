# Publicar o assistente no Hugging Face Spaces

Passo a passo para deixar o assistente no ar para um teste pontual (por
exemplo, para o professor) sem que ninguém precise indexar o banco. O Space
compila o NeoPZ e gera o índice sozinho no build; só a chave da NVIDIA vem de
você, guardada como segredo.

## 1. Criar o Space (uma vez)

1. Entre em <https://huggingface.co> (crie a conta se ainda não tiver).
2. Clique em **New → Space**.
3. Nome: `assistente-labmec` (ou outro). **SDK: Docker**, template **Blank**.
   Hardware: **CPU basic (free)**. Visibilidade: **Public** (veja a seção 4).
4. Crie o Space. Ele fica vazio, esperando os arquivos.

## 2. Guardar a chave da NVIDIA como segredo

No Space: **Settings → Variables and secrets → New secret**.

- Name: `NVIDIA_API_KEY`
- Value: a sua chave `nvapi-...` (a mesma do `.env`)

Segredo não aparece para quem visita o Space nem nos arquivos.

Opcional, só se quiser senha: crie também os segredos `APP_USUARIO` e
`APP_SENHA`. Sem eles, o site abre direto.

## 3. Subir os arquivos (no seu PC, PowerShell)

```powershell
# Um clone separado, para não mexer na sua pasta de trabalho
cd C:\Users\joaof\Documents\programming
git clone --recurse-submodules -b feature/demo-professor https://github.com/joaofrancisco00/assistente-labmec.git assistente-labmec-demo
cd assistente-labmec-demo

# Monta a pasta do Space ao lado do repositório
uv run --no-project python deploy/hf-space/montar_space.py

# Login no Hugging Face: cole o token de escrita quando o terminal pedir
# (crie em https://huggingface.co/settings/tokens, tipo "Write")
uvx --from huggingface_hub hf auth login

# Envia a pasta (troque SEU_USUARIO pelo seu usuário do Hugging Face)
uvx --from huggingface_hub hf upload SEU_USUARIO/assistente-labmec ..\assistente-labmec-demo-space . --repo-type space
```

O Space começa a construir sozinho. Acompanhe em **Logs → Build**.
O primeiro build demora uns 20 a 30 minutos (compila o NeoPZ, instala as
dependências e indexa o banco). Quando aparecer **Running**, o site está no ar
em `https://huggingface.co/spaces/SEU_USUARIO/assistente-labmec`.

Faça uma pergunta de teste antes de mandar o link.

## 4. Uso único: ligar, testar, desligar

- Mande o link ao professor só na hora do teste.
- Quando ele terminar: **Settings → Pause Space** (o link para de responder e
  a chave deixa de ser usada). Para usar de novo, **Restart**.
- Se não for usar mais: **Settings → Delete this Space**.
- Um Space grátis também dorme sozinho depois de 48 h sem visitas.

O código do projeto fica visível na aba **Files** enquanto o Space for
público. Se preferir que não fique, crie o Space como **Private**; aí o
professor precisa de uma conta no Hugging Face e você o adiciona ao Space (ou
a uma organização).

## Como funciona o Space

- `Dockerfile` (cópia de `deploy/hf-space/Dockerfile`): Ubuntu 24.04, NeoPZ
  develop com LAPACK, METIS e OpenMP (os patches de `patches/`), Gmsh,
  nlohmann::json e Eigen para as receitas de integração, `uv sync` com as
  versões do `uv.lock`, índice Chroma e modelos de embeddings e reranker
  baixados no build.
- O app roda com `EXECUTAR_CODIGO=1`: o código gerado é compilado e executado
  dentro do contêiner do Space, nunca no seu PC.
- Uma pergunta por vez (fila do Gradio), para não estourar a cota da chave.
- A CPU grátis tem 2 núcleos: a busca no banco é um pouco mais lenta que no
  seu PC (conte de 30 a 90 s por resposta).
