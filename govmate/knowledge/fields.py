"""CockroachDB pgvector-compatible fields and indexes.

CockroachDB provides a pgvector-compatible ``vector(n)`` type, the ``<=>``
cosine-distance operator and HNSW ``VECTOR INDEX``. django-cockroachdb does not
ship a field for these, so we define them here.
"""

from __future__ import annotations

from typing import Any

from django.db import models


def _format_vector(value: list[float]) -> str:
    return "[" + ",".join(repr(float(x)) for x in value) + "]"


def _parse_vector(value: str) -> list[float]:
    return [float(x) for x in value.strip("[]").split(",") if x]


class VectorField(models.Field):
    """Maps a Python ``list[float]`` to a CockroachDB ``vector(dim)`` column."""

    def __init__(self, dim: int | None = None, *args, **kwargs) -> None:
        self.dim = dim
        super().__init__(*args, **kwargs)

    def deconstruct(self) -> tuple[str, str, list[Any], dict[Any, Any]]:
        name, path, args, kwargs = super().deconstruct()
        if self.dim is not None:
            kwargs["dim"] = self.dim
        return name, path, list(args), kwargs

    def db_type(self, connection) -> str:
        if self.dim is not None:
            return f"vector({self.dim})"
        return "vector"

    def get_internal_type(self) -> str:
        return "VectorField"

    def from_db_value(self, value: Any, expression, connection) -> list[float] | None:
        if value is None:
            return None
        if isinstance(value, list):
            return [float(x) for x in value]
        return _parse_vector(value)

    def to_python(self, value: Any) -> list[float] | None:
        if value is None or isinstance(value, list):
            return value
        return _parse_vector(value)

    def get_prep_value(self, value: Any) -> Any:
        if value is None:
            return None
        return _format_vector(value)


class VectorIndex(models.Index):
    """Renders ``CREATE VECTOR INDEX`` (CockroachDB HNSW) for an embedding column."""

    def create_sql(self, model, schema_editor, using: str = "", **kwargs) -> str:  # type: ignore[override]
        columns = ", ".join(self.fields)
        return (
            f"CREATE VECTOR INDEX IF NOT EXISTS {self.name} ON {model._meta.db_table} ({columns})"
        )

    def remove_sql(self, model, schema_editor, **kwargs) -> str:
        return f"DROP INDEX IF EXISTS {self.name}"
