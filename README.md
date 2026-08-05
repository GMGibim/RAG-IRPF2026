# RAG com Azure AI Services — Manuais do IRPF (Receita Federal)

> **EN** · RAG application answering natural-language questions over Brazilian federal tax (IRPF) manuals, with grounded answers and source citations. **Azure OpenAI** (GPT-4o + text-embedding-3-small) · **Azure AI Search** (vector store, HNSW) · **Azure Functions** (Python v2 API) · **Bicep** IaC. Ingestion pipeline: PDF → recursive chunking → embeddings → vector index.

Aplicação de **RAG (Retrieval-Augmented Generation)** que responde perguntas
sobre uma base documental (manuais do IRPF da Receita Federal) usando
**Azure OpenAI** para embeddings e geração, e **Azure AI Search** como banco
vetorial. A API é exposta via **Azure Functions** (Python v2).

---

## 1. Visão geral

**Problema:** os manuais do IRPF são longos e densos; encontrar a regra exata
(limites de dedução, malha fina, declaração de rendimentos) exige busca manual.

**Solução:** indexamos os manuais em um banco vetorial e, a cada pergunta,
recuperamos os trechos mais relevantes e pedimos ao GPT-4o que responda
**apenas** com base nesse contexto, sempre devolvendo as fontes utilizadas.

## 2. Arquitetura

```
┌───────────┐   POST /api/query    ┌──────────────────────────┐
│  Cliente  │─────────────────────▶│   API (Azure Function)   │
│ (curl /   │                      │      function_app.py     │
│  Postman) │◀─────────────────────│                          │
└───────────┘   answer + sources   └────────┬─────────────────┘
                                            │
                        ┌───────────────────┼───────────────────┐
                        ▼                   ▼                   ▼
                ┌──────────────┐    ┌───────────────┐   ┌──────────────┐
                │ Azure OpenAI │    │ Azure AI      │   │  Chunking /  │
                │ chat + embed │    │ Search (vetor)│   │  Ingestão    │
                └──────────────┘    └───────────────┘   └──────────────┘
```

**Fluxo da query:** pergunta → embedding → busca vetorial (top-k) → monta
contexto → GPT-4o → resposta + fontes.

**Fluxo da ingestão (offline, uma vez):** PDF → chunking → embeddings →
upload no índice do AI Search. Roda pelo script `scripts/ingest_local.py`.

## 3. Estrutura do projeto

```
rag-irpf/
├── function_app.py          # API: /api/query e /api/health
├── host.json
├── requirements.txt
├── local.settings.json      # (NÃO commitar — use o .example)
├── rag/
│   ├── config.py            # lê e normaliza variáveis de ambiente
│   ├── openai_client.py     # embeddings + chat (Azure OpenAI API v1)
│   ├── search_client.py     # índice, upload e busca vetorial
│   └── chunking.py          # leitura de PDF + chunking recursivo
├── scripts/
│   └── ingest_local.py      # pipeline de ingestão (popula o índice)
├── infra/
│   └── main.bicep           # IaC (bônus)
└── data/                    # coloque os PDFs aqui
```

## 4. Como executar localmente

**Pré-requisitos:** Python 3.11+, Azure Functions Core Tools v4, uma conta
Azure com Azure OpenAI e Azure AI Search provisionados.

```bash
# 1. Ambiente virtual
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate    # Linux/Mac

# 2. Dependências
pip install -r requirements.txt

# 3. Configuração
#    Copie o exemplo e preencha suas chaves
copy local.settings.json.example local.settings.json   # Windows

# 4. Coloque os PDFs em data/ e popule o índice (uma vez)
python scripts/ingest_local.py

# 5. Suba a API local
func start
```

**Variáveis de ambiente** (em `local.settings.json`):

| Variável | Descrição |
|---|---|
| `AZURE_OPENAI_ENDPOINT` | Endpoint v1, ex.: `https://<rec>.services.ai.azure.com/openai/v1` |
| `AZURE_OPENAI_KEY` | Chave do Azure OpenAI |
| `AZURE_OPENAI_CHAT_DEPLOYMENT` | Nome do deployment de chat (ex.: `gpt-4o`) |
| `AZURE_OPENAI_EMBEDDING_DEPLOYMENT` | Deployment de embeddings (`text-embedding-3-small`) |
| `AZURE_SEARCH_ENDPOINT` | `https://<nome>.search.windows.net` |
| `AZURE_SEARCH_KEY` | Admin key do AI Search |
| `AZURE_SEARCH_INDEX_NAME` | Nome do índice (ex.: `documents-index`) |

## 5. Como fazer o deploy

```bash
# Publicar a Function App na nuvem
func azure functionapp publish func-<seu-nome>

# Configurar as variáveis de ambiente no recurso (uma vez):
az functionapp config appsettings set -g <grupo> -n func-<seu-nome> --settings \
  AZURE_OPENAI_ENDPOINT="..." AZURE_OPENAI_KEY="..." \
  AZURE_OPENAI_CHAT_DEPLOYMENT="gpt-4o" \
  AZURE_OPENAI_EMBEDDING_DEPLOYMENT="text-embedding-3-small" \
  AZURE_SEARCH_ENDPOINT="..." AZURE_SEARCH_KEY="..." \
  AZURE_SEARCH_INDEX_NAME="documents-index"
```

> A ingestão pode ser feita localmente apontando para o **mesmo** AI Search
> da nuvem; assim a API deployada já encontra o índice populado.

## 6. Exemplos de uso

```bash
# Saúde
curl https://func-<seu-nome>.azurewebsites.net/api/health

# Consulta 1
curl -X POST https://func-<seu-nome>.azurewebsites.net/api/query \
  -H "Content-Type: application/json" \
  -d '{"question": "Qual o limite de dedução do PGBL no IRPF?"}'

# Consulta 2
curl -X POST .../api/query -H "Content-Type: application/json" \
  -d '{"question": "Quem é obrigado a declarar o Imposto de Renda?"}'

# Consulta 3
curl -X POST .../api/query -H "Content-Type: application/json" \
  -d '{"question": "Como funciona a malha fina?"}'
```

Resposta esperada:

```json
{
  "answer": "Resposta gerada pelo modelo com base nos manuais...",
  "sources": [
    { "chunk": "Trecho do manual...", "source": "manual_irpf.pdf", "page": 12, "score": 0.84 }
  ]
}
```

## 7. Decisões técnicas

- **Banco vetorial — Azure AI Search:** padrão da disciplina, integra
  nativamente com o ecossistema Azure e suporta HNSW para busca aproximada
  eficiente. Índice com campos `content`, `source`, `page`, `chunk_index` e
  `content_vector` (1536 dims, compatível com `text-embedding-3-small`).
- **Chunking — recursivo por caracteres com overlap (~1000/150):** os manuais
  têm estrutura em parágrafos e seções; quebrar primeiro por parágrafo preserva
  coerência semântica, e a sobreposição evita perda de contexto na fronteira.
- **Modelos:** `text-embedding-3-small` (custo/qualidade) e `gpt-4o` (geração).
- **API v1 do Azure OpenAI:** usa o client `OpenAI` apontando o `base_url` para
  `.../openai/v1`, dispensando o parâmetro `api-version`.
- **Azure Functions Python v2:** modelo de decorators (`@app.route`), com a
  lógica isolada no pacote `rag/` (cada arquivo com responsabilidade única).

## 8. Boas práticas

- Segredos ficam em `local.settings.json` (no `.gitignore`) ou nos app settings
  do recurso — nunca no código.
- `rag/` é um pacote com `__init__.py`, evitando erros de `ModuleNotFoundError`
  no worker indexing das Functions.
