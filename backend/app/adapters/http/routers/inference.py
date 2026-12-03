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


@router.post("/deepseek", response_model=ApiResponse[dict[str, str]])
async def infer_with_deepseek(
    body: InferenceRequest,
    request: Request,
    profile: ProfileDTO = Depends(require_profile),
    ctx: AuditContext = Depends(audit_context),
) -> ApiResponse[dict[str, str]]:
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
            content = response.json()["choices"][0]["message"]["content"]
            if not isinstance(content, str) or not content:
                raise ValueError("empty completion")
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
        # Never log full error URLs, payloads, keys, or analyzed text.
        raise ServiceUnavailableError(
            f"DeepSeek inference failed ({type(exc).__name__})",
        ) from exc

    return ApiResponse.ok(data={"content": content}, message="Inference completed")
