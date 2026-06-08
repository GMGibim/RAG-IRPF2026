"""
Smoke test dos servicos Azure — roda ANTES da ingestao pra confirmar que
tudo esta online e configurado corretamente.

Como rodar (raiz do projeto, venv ativa):
    python scripts/check_services.py

Testa, de forma independente:
  1. Leitura das variaveis de ambiente
  2. Azure OpenAI — embeddings
  3. Azure OpenAI — chat
  4. Azure AI Search — conectividade e existencia do indice
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

OK = "[ OK ]"
FAIL = "[FALHA]"


def _load_local_settings() -> None:
    settings_path = ROOT / "local.settings.json"
    if not settings_path.exists():
        print(f"{FAIL} local.settings.json nao encontrado. Crie a partir do .example.")
        return
    data = json.loads(settings_path.read_text(encoding="utf-8"))
    for key, value in data.get("Values", {}).items():
        os.environ.setdefault(key, value)


def check_config():
    from rag import config
    print("\n--- 1. Configuracao ---")
    print(f"{OK} OpenAI base_url : {config.AZURE_OPENAI_BASE_URL}")
    print(f"{OK} Chat deployment : {config.CHAT_DEPLOYMENT}")
    print(f"{OK} Embed deployment: {config.EMBEDDING_DEPLOYMENT}")
    print(f"{OK} Search endpoint : {config.SEARCH_ENDPOINT}")
    print(f"{OK} Indice          : {config.SEARCH_INDEX_NAME}")
    return config


def check_embeddings():
    print("\n--- 2. Azure OpenAI: embeddings ---")
    try:
        from rag.openai_client import get_embedding
        vec = get_embedding("ping")
        print(f"{OK} Embedding gerado. Dimensoes: {len(vec)}")
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"{FAIL} {type(exc).__name__}: {exc}")
        return False


def check_chat():
    print("\n--- 3. Azure OpenAI: chat ---")
    try:
        from rag.openai_client import get_chat_completion
        ans = get_chat_completion(
            question="Responda apenas: pong",
            context="(sem contexto, apenas teste de conectividade)",
        )
        print(f"{OK} Chat respondeu: {ans[:80]!r}")
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"{FAIL} {type(exc).__name__}: {exc}")
        return False


def check_search(config):
    print("\n--- 4. Azure AI Search ---")
    try:
        from azure.core.credentials import AzureKeyCredential
        from azure.search.documents.indexes import SearchIndexClient

        client = SearchIndexClient(
            endpoint=config.SEARCH_ENDPOINT,
            credential=AzureKeyCredential(config.SEARCH_KEY),
        )
        names = list(client.list_index_names())
        print(f"{OK} Conectado. Indices existentes: {names or '(nenhum ainda)'}")
        if config.SEARCH_INDEX_NAME in names:
            idx_client = client.get_search_client(config.SEARCH_INDEX_NAME) \
                if hasattr(client, "get_search_client") else None
            print(f"{OK} O indice '{config.SEARCH_INDEX_NAME}' ja existe.")
            try:
                from rag.search_client import _search_client
                count = _search_client().get_document_count()
                print(f"{OK} Documentos no indice: {count}")
            except Exception:
                pass
        else:
            print(f"   (aviso) Indice '{config.SEARCH_INDEX_NAME}' ainda nao existe — "
                  "sera criado ao rodar a ingestao.")
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"{FAIL} {type(exc).__name__}: {exc}")
        return False


def main():
    _load_local_settings()
    try:
        config = check_config()
    except Exception as exc:  # noqa: BLE001
        print(f"{FAIL} Erro lendo configuracao: {exc}")
        return

    results = {
        "embeddings": check_embeddings(),
        "chat": check_chat(),
        "search": check_search(config),
    }

    print("\n========== RESUMO ==========")
    for name, ok in results.items():
        print(f"  {OK if ok else FAIL}  {name}")
    if all(results.values()):
        print("\nTudo online. Pode rodar:  python scripts/ingest_local.py")
    else:
        print("\nCorrija as falhas acima antes de seguir.")


if __name__ == "__main__":
    main()
