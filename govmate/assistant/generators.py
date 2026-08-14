"""Answer generators for the caseworker assistant.

- ``TemplateGenerator`` produces a deterministic, grounded answer from the
  retrieved knowledge and journey context. It works without AWS and is used for
  tests and the local demo. Output is clearly labelled as demo content.
- ``BedrockGenerator`` calls Amazon Bedrock (Claude) with a grounded prompt and
  is enabled only when AWS credentials are configured.
"""

from __future__ import annotations

from typing import Any

from django.conf import settings

DEMO_DISCLAIMER = (
    "[DEMO AI response] Generated from clearly-labelled test knowledge. "
    "Not official government advice; verify with the cited sources."
)
NO_KNOWLEDGE_MESSAGE = (
    "We don't have information about that yet. A content administrator needs "
    "to add an approved, verified source before we can answer."
)


def _citation(source: dict[str, Any], relevance: float | None) -> dict[str, Any]:
    return {
        "title": source.get("title", ""),
        "official_source_url": source.get("official_source_url", ""),
        "agency": source.get("agency", ""),
        "is_demo_data": source.get("is_demo_data", False),
        "relevance": relevance,
    }


class TemplateGenerator:
    """Deterministic, extractive answer assembly (no external model)."""

    def generate(
        self,
        question: str,
        chunks: list[dict[str, Any]],
        journey,
        extra_context: list[str] | None = None,
    ) -> dict[str, Any]:
        lines: list[str] = [DEMO_DISCLAIMER, ""]

        if chunks:
            best = chunks[0]
            lines.append("Based on the information we have:")
            lines.append(f"- {best['content']}")
            lines.append("")
        else:
            lines.append(NO_KNOWLEDGE_MESSAGE)
            lines.append("")

        journey_advice = _journey_advice(journey)
        if journey_advice:
            lines.append(journey_advice)
            lines.append("")

        if extra_context:
            lines.append("Relevant context for this turn:")
            for block in extra_context:
                if block.strip():
                    lines.append(f"- {block.strip()}")
            lines.append("")

        citations = [_citation(r["source"], r.get("relevance")) for r in chunks]

        if citations:
            lines.append("Sources you can check:")
            for index, citation in enumerate(citations, start=1):
                url = citation["official_source_url"] or "(no official URL in demo data)"
                demo = " [demo content]" if citation["is_demo_data"] else ""
                lines.append(f"[{index}] {citation['title']} — {url}{demo}")

        return {"content": "\n".join(lines).strip(), "citations": citations}


def _journey_advice(journey) -> str | None:
    if journey is None:
        return None
    progress = journey.progress_percentage
    current = journey.current_step
    step_line = (
        f" your next step is '{current.title}'" if current else " your checklist is complete"
    )
    required = list(journey.service.required_documents.values_list("name", flat=True))
    docs_line = f" Typical documents: {', '.join(required)}." if required else ""
    return (
        f"Your journey is {progress}% complete;{step_line}.{docs_line} "
        f"You can keep managing it under 'My journey'."
    )


class BedrockGenerator:
    """Grounded Claude answer via Amazon Bedrock (requires AWS credentials)."""

    def __init__(self, model_id: str | None = None) -> None:
        self.model_id = model_id or settings.BEDROCK_AGENT_MODEL_ID

    def generate(
        self,
        question: str,
        chunks: list[dict[str, Any]],
        journey,
        extra_context: list[str] | None = None,
    ) -> dict[str, Any]:
        import json

        import boto3  # local import: only needed when this backend is selected

        if not chunks:
            return TemplateGenerator().generate(question, chunks, journey, extra_context)

        context_blocks = []
        for index, result in enumerate(chunks, start=1):
            source = result["source"]
            context_blocks.append(
                f"[{index}] (source: {source['title']}, agency {source['agency']})\n"
                f"{result['content']}"
            )
        context = "\n\n".join(context_blocks)

        system = (
            "You are GovMate, a government caseworker. Answer the citizen's "
            f"question using ONLY the provided sources [{1}..{len(chunks)}]. "
            "Use inline citation markers like [1] after each claim. If the "
            "sources do not contain the answer, say you don't know. Keep the "
            "answer concise and in the citizen's language."
        )
        user_prompt = f"Question: {question}\n\nContext:\n{context}"
        if extra_context:
            user_prompt += "\n\nAdditional context:\n" + "\n".join(
                f"- {b}" for b in extra_context if b.strip()
            )

        client = boto3.client("bedrock-runtime", region_name=settings.AWS_REGION)
        payload = json.dumps(
            {
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": 512,
                "system": system,
                "messages": [{"role": "user", "content": user_prompt}],
            }
        )
        response = client.invoke_model(
            modelId=self.model_id,
            body=payload,
            contentType="application/json",
            accept="application/json",
        )
        answer = json.loads(response["body"].read())["content"][0]["text"]
        citations = [_citation(r["source"], r.get("relevance")) for r in chunks]
        return {"content": answer.strip(), "citations": citations}


def get_generator():
    backend = getattr(settings, "GOVMATE_AGENT_BACKEND", "template")
    if backend == "bedrock":
        return BedrockGenerator()
    return TemplateGenerator()
