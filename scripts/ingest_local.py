"""
Script de ingestao local: cria o indice e popula o Azure AI Search com os
PDFs da pasta data/.

Como rodar (na raiz do projeto, com a venv ativa):
    python scripts/ingest_local.py

O script carrega as variaveis do local.settings.json automaticamente, entao
nao e preciso exportar nada na mao.
"""
import json
import os
import sys
from pathlib import Path

# Garante que a raiz do projeto esteja no sys.path para importar o pacote rag.
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def _load_local_settings() -> None:
    """Le os Values do local.settings.json para dentro de os.environ."""
    settings_path = ROOT / "local.settings.json"
    if not settings_path.exists():
        print("Aviso: local.settings.json nao encontrado; usando variaveis do ambiente.")
        return
    data = json.loads(settings_path.read_text(encoding="utf-8"))
    for key, value in data.get("Values", {}).items():
        os.environ.setdefault(key, value)


def main() -> None:
    _load_local_settings()

    # Import depois de carregar o ambiente (config le os env vars no import).
    from rag import config
    from rag.chunking import chunk_document
    from rag.openai_client import get_embeddings
    from rag.search_client import create_index, upload_chunks

    data_dir = ROOT / "data"
    pdfs = sorted(data_dir.glob("*.pdf"))
    if not pdfs:
        print(f"Nenhum PDF encontrado em {data_dir}. Coloque seus arquivos la.")
        return

    print(f"Criando/atualizando indice '{config.SEARCH_INDEX_NAME}'...")
    create_index()

    total_chunks = 0
    for pdf in pdfs:
        print(f"\nProcessando {pdf.name} ...")
        chunks = chunk_document(pdf)
        print(f"  -> {len(chunks)} chunks gerados. Gerando embeddings...")

        # Embeddings em lotes para nao estourar limites da API.
        vectors: list[list[float]] = []
        batch_size = 64
        for i in range(0, len(chunks), batch_size):
            batch = chunks[i:i + batch_size]
            vectors.extend(get_embeddings([c["content"] for c in batch]))

        uploaded = upload_chunks(chunks, vectors)
        total_chunks += uploaded
        print(f"  -> {uploaded} chunks indexados.")

    print(f"\nConcluido. Total de {total_chunks} chunks no indice.")


if __name__ == "__main__":
    main()
