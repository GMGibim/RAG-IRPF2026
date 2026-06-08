"""
API de consulta RAG (Azure Functions, modelo Python v2).

Endpoints:
  GET  /api/health  -> verificacao simples de que a API esta no ar
  POST /api/query   -> recebe {"question": "..."} e devolve resposta + fontes

A ingestao (chunking + indexacao) e feita pelo script scripts/ingest_local.py,
que popula o indice no Azure AI Search uma unica vez. A API deployada so
precisa consultar esse indice.
"""
import json
import logging

import azure.functions as func

from rag import config
from rag.openai_client import get_chat_completion, get_embedding
from rag.search_client import vector_search

app = func.FunctionApp(http_auth_level=func.AuthLevel.ANONYMOUS)


@app.route(route="health", methods=["GET"])
def health(req: func.HttpRequest) -> func.HttpResponse:
    return func.HttpResponse(
        json.dumps({"status": "ok", "index": config.SEARCH_INDEX_NAME}),
        mimetype="application/json",
    )


@app.route(route="query", methods=["POST"])
def query(req: func.HttpRequest) -> func.HttpResponse:
    # 1) Le e valida a pergunta
    try:
        body = req.get_json()
    except ValueError:
        return _error("Corpo da requisicao deve ser JSON.", 400)

    question = (body or {}).get("question", "").strip()
    if not question:
        return _error("Campo 'question' e obrigatorio.", 400)

    try:
        # 2) Gera o embedding da pergunta
        query_vector = get_embedding(question)

        # 3) Busca vetorial: recupera os k chunks mais relevantes
        sources = vector_search(query_vector, k=config.TOP_K)

        if not sources:
            return func.HttpResponse(
                json.dumps({
                    "answer": "Nao encontrei informacoes relevantes nos documentos.",
                    "sources": [],
                }, ensure_ascii=False),
                mimetype="application/json",
            )

        # 4) Monta o contexto e chama o LLM
        context = "\n\n---\n\n".join(
            f"[Fonte: {s['source']}, pagina {s['page']}]\n{s['chunk']}"
            for s in sources
        )
        answer = get_chat_completion(question, context)

        # 5) Retorna resposta + fontes
        payload = {"answer": answer, "sources": sources}
        return func.HttpResponse(
            json.dumps(payload, ensure_ascii=False),
            mimetype="application/json",
        )
    except Exception as exc:  # noqa: BLE001
        logging.exception("Erro ao processar a query")
        return _error(f"Erro interno: {exc}", 500)


def _error(message: str, status: int) -> func.HttpResponse:
    return func.HttpResponse(
        json.dumps({"error": message}, ensure_ascii=False),
        status_code=status,
        mimetype="application/json",
    )
