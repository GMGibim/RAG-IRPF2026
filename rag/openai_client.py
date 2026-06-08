"""
Cliente do Azure OpenAI usando a API v1.

Na API v1 usamos o client generico `OpenAI` apontando o base_url para
o endpoint .../openai/v1 do recurso Azure. O parametro `model` recebe o
NOME DO DEPLOYMENT (e nao o nome do modelo da OpenAI publica).
"""
from functools import lru_cache

from openai import OpenAI

from rag import config


@lru_cache(maxsize=1)
def _client() -> OpenAI:
    return OpenAI(
        base_url=config.AZURE_OPENAI_BASE_URL,
        api_key=config.AZURE_OPENAI_KEY,
    )


def get_embedding(text: str) -> list[float]:
    """Gera o embedding de um unico texto."""
    resp = _client().embeddings.create(
        model=config.EMBEDDING_DEPLOYMENT,
        input=text,
    )
    return resp.data[0].embedding


def get_embeddings(texts: list[str]) -> list[list[float]]:
    """Gera embeddings em lote (mais eficiente para a ingestao)."""
    resp = _client().embeddings.create(
        model=config.EMBEDDING_DEPLOYMENT,
        input=texts,
    )
    # A API retorna na mesma ordem do input.
    return [item.embedding for item in resp.data]


def get_chat_completion(question: str, context: str) -> str:
    """Monta o prompt RAG e retorna a resposta do modelo de chat."""
    system_prompt = (
        "Voce e um assistente que responde EXCLUSIVAMENTE com base no contexto "
        "fornecido abaixo. Se a resposta nao estiver no contexto, diga claramente "
        "que nao encontrou a informacao nos documentos. Responda em portugues, de "
        "forma objetiva, e cite trechos quando util."
    )
    user_prompt = (
        f"Contexto extraido dos documentos:\n\n{context}\n\n"
        f"Pergunta do usuario: {question}"
    )
    resp = _client().chat.completions.create(
        model=config.CHAT_DEPLOYMENT,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.2,
    )
    return resp.choices[0].message.content
