"""
Centraliza a leitura das variaveis de ambiente e normaliza os endpoints.

Por que normalizar? Endpoints colados do portal as vezes vem com lixo
(aspas, colchetes, barras sobrando). Aqui reconstruimos a URL a partir do
scheme + host, garantindo que o endpoint do OpenAI termine em /openai/v1.
"""
import os
from urllib.parse import urlparse


def _env(name: str, required: bool = True, default: str | None = None) -> str | None:
    value = os.environ.get(name, default)
    if value is not None:
        value = value.strip().strip('"').strip()
    if required and not value:
        raise RuntimeError(f"Variavel de ambiente obrigatoria nao definida: {name}")
    return value


def _base_url(raw: str | None) -> str | None:
    """Reconstroi https://host a partir de uma URL possivelmente suja."""
    if not raw:
        return None
    parsed = urlparse(raw)
    if not parsed.scheme or not parsed.netloc:
        # fallback: tenta limpar manualmente
        cleaned = raw.strip(' "[]()')
        parsed = urlparse(cleaned)
    return f"{parsed.scheme}://{parsed.netloc}"


# --- Azure OpenAI (API v1) ---
# O endpoint v1 precisa terminar em /openai/v1. Reconstruimos a partir do host.
AZURE_OPENAI_BASE_URL = (_base_url(_env("AZURE_OPENAI_ENDPOINT")) or "") + "/openai/v1"
AZURE_OPENAI_KEY = _env("AZURE_OPENAI_KEY")
CHAT_DEPLOYMENT = _env("AZURE_OPENAI_CHAT_DEPLOYMENT", default="gpt-4o")
EMBEDDING_DEPLOYMENT = _env("AZURE_OPENAI_EMBEDDING_DEPLOYMENT", default="text-embedding-3-small")

# text-embedding-3-small tem 1536 dimensoes.
EMBEDDING_DIMENSIONS = int(_env("EMBEDDING_DIMENSIONS", required=False, default="1536"))

# --- Azure AI Search ---
SEARCH_ENDPOINT = _base_url(_env("AZURE_SEARCH_ENDPOINT"))
SEARCH_KEY = _env("AZURE_SEARCH_KEY")
SEARCH_INDEX_NAME = _env("AZURE_SEARCH_INDEX_NAME", default="documents-index")

# --- Parametros do RAG ---
TOP_K = int(_env("RAG_TOP_K", required=False, default="4"))
CHUNK_SIZE = int(_env("CHUNK_SIZE", required=False, default="1000"))
CHUNK_OVERLAP = int(_env("CHUNK_OVERLAP", required=False, default="150"))
