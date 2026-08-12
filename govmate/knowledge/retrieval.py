"""Vector retrieval over approved knowledge chunks.

Only chunks whose source is approved, active and unexpired are returned, and
results carry enough source metadata to serve as citations.
"""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.db import connection

from .embeddings import get_embedding_backend
from .fields import _format_vector

_APPROVED = "approved"


def search_knowledge(
    query: str,
    *,
    language: str | None = None,
    country: str | None = None,
    category: str | None = None,
    service: str | None = None,
    limit: int = 5,
) -> list[dict[str, Any]]:
    """Semantic search over approved, active knowledge chunks."""
    query = query.strip()
    if not query:
        return []

    vector = _format_vector(get_embedding_backend().embed([query])[0])
    language = language or settings.GOVMATE_DEFAULT_LANGUAGE
    country = country or settings.GOVMATE_COUNTRY
    limit = max(1, min(int(limit), 20))

    filters = [
        "c.is_active = TRUE",
        "s.is_active = TRUE",
        "s.verification_status = %s",
        "(s.expiration_date IS NULL OR s.expiration_date > CURRENT_DATE)",
        "c.language = %s",
        "s.country = %s",
    ]
    # Params must follow the order placeholders appear in the SQL text:
    # SELECT vector, WHERE params, category/service slugs, ORDER BY vector, LIMIT.
    params: list[Any] = [vector, _APPROVED, language, country]
    if category:
        filters.append("sv.category_id = (SELECT id FROM services_category WHERE slug = %s)")
        params.append(category)
    if service:
        filters.append("s.service_id = (SELECT id FROM services_governmentservice WHERE slug = %s)")
        params.append(service)
    where = " AND ".join(filters)
    params.extend([vector, limit])

    sql = f"""
        SELECT
            c.id AS chunk_id,
            c.content,
            c.section_title,
            c.page_number,
            c.chunk_position,
            1 - (c.embedding <=> %s::vector) AS relevance,
            s.id AS source_id,
            s.title AS source_title,
            s.official_source_url,
            s.language,
            s.country,
            s.effective_date,
            s.last_verified_at,
            s.is_demo_data,
            s.source_type,
            a.name AS agency_name
        FROM knowledge_knowledgechunk c
        JOIN knowledge_knowledgesource s ON s.id = c.knowledge_source_id
        JOIN agencies_governmentagency a ON a.id = s.agency_id
        LEFT JOIN services_governmentservice sv ON sv.id = s.service_id
        WHERE {where}
        ORDER BY c.embedding <=> %s::vector ASC
        LIMIT %s
    """

    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        rows = cursor.fetchall()
        columns = [col[0] for col in cursor.description]

    results: list[dict[str, Any]] = []
    for row in rows:
        item = dict(zip(columns, row, strict=False))
        results.append(
            {
                "chunk_id": item["chunk_id"],
                "content": item["content"],
                "section_title": item["section_title"],
                "page_number": item["page_number"],
                "relevance": (
                    round(float(item["relevance"]), 4) if item["relevance"] is not None else None
                ),
                "source": {
                    "id": item["source_id"],
                    "title": item["source_title"],
                    "official_source_url": item["official_source_url"],
                    "source_type": item["source_type"],
                    "agency": item["agency_name"],
                    "language": item["language"],
                    "country": item["country"],
                    "effective_date": item["effective_date"],
                    "last_verified_at": item["last_verified_at"],
                    "is_demo_data": item["is_demo_data"],
                },
            }
        )
    return results
