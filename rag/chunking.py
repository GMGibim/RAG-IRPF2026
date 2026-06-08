"""
Ingestao e chunking de documentos.

Estrategia de chunking: recursiva por caracteres com sobreposicao (overlap).
Justificativa: os manuais do IRPF / legislacao tem estrutura em paragrafos e
secoes. Quebrar primeiro em paragrafos preserva a coerencia semantica; quando
um paragrafo excede o tamanho alvo, quebramos por sentenca e, em ultimo caso,
por palavras. A sobreposicao evita perder contexto que cai na fronteira de
dois chunks (ex.: uma regra que comeca no fim de um chunk e termina no proximo).
"""
import re
from pathlib import Path

from pypdf import PdfReader

from rag import config

_PARAGRAPH_SPLIT = re.compile(r"\n\s*\n")
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")


def load_pdf(path: str | Path) -> list[tuple[int, str]]:
    """Le um PDF e retorna lista de (numero_pagina, texto)."""
    reader = PdfReader(str(path))
    pages = []
    for i, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        text = re.sub(r"[ \t]+", " ", text).strip()
        if text:
            pages.append((i, text))
    return pages


def _split_recursive(text: str, chunk_size: int) -> list[str]:
    """Quebra um texto em pedacos <= chunk_size respeitando fronteiras."""
    if len(text) <= chunk_size:
        return [text]

    # 1) tenta por paragrafo
    units = _PARAGRAPH_SPLIT.split(text)
    if len(units) == 1:
        # 2) tenta por sentenca
        units = _SENTENCE_SPLIT.split(text)
    if len(units) == 1:
        # 3) ultimo recurso: por palavras
        units = text.split(" ")

    chunks: list[str] = []
    current = ""
    for unit in units:
        candidate = (current + " " + unit).strip() if current else unit
        if len(candidate) <= chunk_size:
            current = candidate
        else:
            if current:
                chunks.append(current)
            # se a propria unidade ja e maior que chunk_size, corta forcado
            if len(unit) > chunk_size:
                for j in range(0, len(unit), chunk_size):
                    chunks.append(unit[j:j + chunk_size])
                current = ""
            else:
                current = unit
    if current:
        chunks.append(current)
    return chunks


def _apply_overlap(chunks: list[str], overlap: int) -> list[str]:
    """Adiciona sobreposicao copiando o final do chunk anterior."""
    if overlap <= 0 or len(chunks) <= 1:
        return chunks
    result = [chunks[0]]
    for prev, cur in zip(chunks, chunks[1:]):
        tail = prev[-overlap:]
        result.append((tail + " " + cur).strip())
    return result


def chunk_document(path: str | Path) -> list[dict]:
    """
    Processa um PDF e retorna uma lista de chunks no formato:
    {"content": str, "source": str, "page": int, "chunk_index": int}
    """
    path = Path(path)
    source = path.name
    out: list[dict] = []
    idx = 0
    for page_number, page_text in load_pdf(path):
        pieces = _split_recursive(page_text, config.CHUNK_SIZE)
        pieces = _apply_overlap(pieces, config.CHUNK_OVERLAP)
        for piece in pieces:
            piece = piece.strip()
            if not piece:
                continue
            out.append({
                "content": piece,
                "source": source,
                "page": page_number,
                "chunk_index": idx,
            })
            idx += 1
    return out
