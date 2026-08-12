"""Embedding backends.

- ``HashEmbeddingBackend`` is deterministic and works without any AWS access:
  a vocabulary bag-of-words vector, so overlapping vocabulary ranks related
  chunks sensibly for tests and local demos.
- ``BedrockEmbeddingBackend`` calls Amazon Bedrock (Titan) for real semantic
  embeddings and is used once AWS credentials are configured.
"""

from __future__ import annotations

import hashlib
import math
import re

from django.conf import settings

_WORD = re.compile(r"[a-z0-9àâäçéèêëîïôöùûü']+", re.IGNORECASE)


class HashEmbeddingBackend:
    """Deterministic vocabulary-based embeddings (no external dependencies)."""

    def __init__(self, dim: int | None = None) -> None:
        self.dim = dim or settings.GOVMATE_EMBEDDING_DIM

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(text) for text in texts]

    def _embed_one(self, text: str) -> list[float]:
        vector = [0.0] * self.dim
        for token in _WORD.findall(text.lower()):
            digest = hashlib.blake2b(token.encode(), digest_size=8).digest()
            index = int.from_bytes(digest, "big") % self.dim
            vector[index] += 1.0
        norm = math.sqrt(sum(x * x for x in vector))
        if norm == 0:
            return vector
        return [x / norm for x in vector]


class BedrockEmbeddingBackend:
    """Amazon Bedrock Titan embeddings (requires AWS credentials)."""

    def __init__(self, model_id: str | None = None, dim: int | None = None) -> None:
        self.model_id = model_id or settings.BEDROCK_EMBEDDING_MODEL_ID
        self.dim = dim or settings.GOVMATE_EMBEDDING_DIM

    def embed(self, texts: list[str]) -> list[list[float]]:
        import json

        import boto3  # local import: only required when this backend is selected

        client = boto3.client("bedrock-runtime", region_name=settings.AWS_REGION)
        results: list[list[float]] = []
        for text in texts:
            body = json.dumps({"inputText": text, "dimensions": self.dim, "normalize": True})
            response = client.invoke_model(
                modelId=self.model_id,
                body=body,
                contentType="application/json",
                accept="application/json",
            )
            payload = json.loads(response["body"].read())
            results.append(payload["embedding"])
        return results


def get_embedding_backend():
    backend_name = getattr(settings, "GOVMATE_EMBEDDING_BACKEND", "hash")
    if backend_name == "bedrock":
        return BedrockEmbeddingBackend()
    return HashEmbeddingBackend()
