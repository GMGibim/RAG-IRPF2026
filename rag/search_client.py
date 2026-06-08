"""
Camada do Azure AI Search: criacao do indice vetorial, upload de chunks e
busca vetorial (k vizinhos mais proximos).
"""
import re
from functools import lru_cache

from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.indexes.models import (
    HnswAlgorithmConfiguration,
    SearchableField,
    SearchField,
    SearchFieldDataType,
    SearchIndex,
    SimpleField,
    VectorSearch,
    VectorSearchProfile,
)
from azure.search.documents.models import VectorizedQuery

from rag import config

_INVALID_KEY_CHARS = re.compile(r"[^A-Za-z0-9_\-=]")


@lru_cache(maxsize=1)
def _index_client() -> SearchIndexClient:
    return SearchIndexClient(
        endpoint=config.SEARCH_ENDPOINT,
        credential=AzureKeyCredential(config.SEARCH_KEY),
    )


@lru_cache(maxsize=1)
def _search_client() -> SearchClient:
    return SearchClient(
        endpoint=config.SEARCH_ENDPOINT,
        index_name=config.SEARCH_INDEX_NAME,
        credential=AzureKeyCredential(config.SEARCH_KEY),
    )


def create_index() -> None:
    """Cria (ou atualiza) o indice vetorial com os campos exigidos."""
    fields = [
        SimpleField(name="id", type=SearchFieldDataType.String, key=True),
        SearchableField(name="content", type=SearchFieldDataType.String),
        SimpleField(name="source", type=SearchFieldDataType.String,
                    filterable=True, facetable=True),
        SimpleField(name="page", type=SearchFieldDataType.Int32, filterable=True),
        SimpleField(name="chunk_index", type=SearchFieldDataType.Int32),
        SearchField(
            name="content_vector",
            type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
            searchable=True,
            vector_search_dimensions=config.EMBEDDING_DIMENSIONS,
            vector_search_profile_name="hnsw-profile",
        ),
    ]

    vector_search = VectorSearch(
        algorithms=[HnswAlgorithmConfiguration(name="hnsw-config")],
        profiles=[
            VectorSearchProfile(
                name="hnsw-profile",
                algorithm_configuration_name="hnsw-config",
            )
        ],
    )

    index = SearchIndex(
        name=config.SEARCH_INDEX_NAME,
        fields=fields,
        vector_search=vector_search,
    )
    _index_client().create_or_update_index(index)


def _make_key(source: str, page: int, chunk_index: int) -> str:
    raw = f"{source}-{page}-{chunk_index}"
    return _INVALID_KEY_CHARS.sub("_", raw)


def upload_chunks(chunks: list[dict], vectors: list[list[float]]) -> int:
    """Sobe os chunks (com seus vetores) para o indice. Retorna o total."""
    documents = []
    for chunk, vector in zip(chunks, vectors):
        documents.append({
            "id": _make_key(chunk["source"], chunk["page"], chunk["chunk_index"]),
            "content": chunk["content"],
            "source": chunk["source"],
            "page": chunk["page"],
            "chunk_index": chunk["chunk_index"],
            "content_vector": vector,
        })
    # Upload em lotes de 1000 (limite de batch do AI Search).
    total = 0
    for i in range(0, len(documents), 1000):
        batch = documents[i:i + 1000]
        _search_client().upload_documents(documents=batch)
        total += len(batch)
    return total


def vector_search(query_vector: list[float], k: int) -> list[dict]:
    """Retorna os k chunks mais relevantes para o vetor da query."""
    vq = VectorizedQuery(
        vector=query_vector,
        k_nearest_neighbors=k,
        fields="content_vector",
    )
    results = _search_client().search(
        search_text=None,
        vector_queries=[vq],
        select=["content", "source", "page", "chunk_index"],
        top=k,
    )
    out = []
    for r in results:
        out.append({
            "chunk": r["content"],
            "source": r["source"],
            "page": r["page"],
            "score": r.get("@search.score"),
        })
    return out
