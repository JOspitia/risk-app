"""Temporary DeepSeek inference proxy for local validation.

Message content is forwarded to an external provider. The key exists only in
the backend and is neither logged nor returned to the client.
"""

from __future__ import annotations

import httpx
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.adapters.http.deps import audit_context, require_profile
from app.adapters.http.responses import ApiResponse
from app.application.audit.context import AuditContext
from app.application.dto.profile import ProfileDTO
from app.domain.errors import ServiceUnavailableError

router = APIRouter(prefix="/api/v1/inference", tags=["inference"])
DEEPSEEK_URL = "https://api.deepseek.com/chat/completions"


class InferenceMessage(BaseModel):
    role: str = Field(pattern="^(system|user)$")
    content: str = Field(min_length=1, max_length=120_000)


class InferenceRequest(BaseModel):
    model: str = Field(pattern="^deepseek-chat$")
    messages: list[InferenceMessage] = Field(min_length=1, max_length=2)
    temperature: float = Field(ge=0, le=1)
    max_tokens: int = Field(ge=1, le=8192)


class InferenceResult(BaseModel):
    """One completion and the metadata the client needs to read it.

    `finish_reason` and `completion_tokens` are metadata of the call: they carry
    no document text. Without them the client cannot tell a truncated answer
    from an invalid one, and a truncated answer is retried unchanged (ADR-94).
    """

    content: str
    finish_reason: str | None = None
    completion_tokens: int | None = None


@router.post("/deepseek", response_model=ApiResponse[InferenceResult])
async def infer_with_deepseek(
    body: InferenceRequest,
    request: Request,
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
) -> ApiResponse[InferenceResult]:
    """Forward one inference request. Requires login and `documents.analyze`."""
    ctx.require("documents.analyze")
    config = request.app.state.config
    if not config.deepseek_api_key:
        raise ServiceUnavailableError("DeepSeek is not configured on this server")

    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            response = await client.post(
                DEEPSEEK_URL,
                headers={"Authorization": f"Bearer {config.deepseek_api_key}"},
                json={
                    "model": body.model,
                    "messages": [message.model_dump() for message in body.messages],
                    "temperature": body.temperature,
                    "max_tokens": body.max_tokens,
                    "response_format": {"type": "json_object"},
                    "stream": False,
                },
            )
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict):
                raise ValueError("unexpected completion payload")
            choice = payload["choices"][0]
            content = choice["message"]["content"]
            if not isinstance(content, str) or not content:
                raise ValueError("empty completion")
            finish_reason = choice.get("finish_reason")
            if finish_reason is not None and not isinstance(finish_reason, str):
                raise ValueError("invalid finish reason")
            usage = payload.get("usage")
            completion_tokens = usage.get("completion_tokens") if isinstance(usage, dict) else None
            if completion_tokens is not None and not isinstance(completion_tokens, int):
                raise ValueError("invalid completion tokens")
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
        # Never log full error URLs, payloads, keys, or analyzed text.
        raise ServiceUnavailableError(
            f"DeepSeek inference failed ({type(exc).__name__})",
        ) from exc

    return ApiResponse.ok(
        data=InferenceResult(
            content=content,
            finish_reason=finish_reason,
            completion_tokens=completion_tokens,
        ),
        message="Inference completed",
    )
