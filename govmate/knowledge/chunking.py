"""Deterministic text chunking for knowledge ingestion."""

from __future__ import annotations

import re

_PARAGRAPH_SPLIT = re.compile(r"\n\s*\n")


def chunk_text(
    text: str,
    target_chars: int = 600,
    overlap_chars: int = 80,
) -> list[str]:
    """Split text into paragraph-aligned chunks of roughly ``target_chars``.

    Chunks never split a paragraph; consecutive paragraphs are merged up to the
    target size. ``overlap_chars`` carries the tail of the previous chunk into
    the next to preserve context across boundaries.
    """
    paragraphs = [p.strip() for p in _PARAGRAPH_SPLIT.split(text) if p.strip()]
    if not paragraphs:
        return []

    chunks: list[str] = []
    current = ""
    for paragraph in paragraphs:
        if current and len(current) + len(paragraph) + 1 > target_chars:
            chunks.append(current)
            current = current[-overlap_chars:] if overlap_chars else ""
        current = f"{current}\n{paragraph}".strip() if current else paragraph
    if current:
        chunks.append(current)
    return chunks
