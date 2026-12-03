"""Temporary DeepSeek inference proxy for local validation.

Message content is forwarded to an external provider. The key exists only in
the backend and is neither logged nor returned to the client.
"""

from __future__ import annotations

import httpx
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.adapters.http.deps import contexto_auditoria, requiere_perfil
from app.adapters.http.responses import Respuesta
from app.application.audit.context import AuditContext
from app.application.dto.profile import ProfileDTO
from app.domain.errors import ServiceUnavailableError

router = APIRouter(prefix="/api/v1/inference", tags=["inference"])
URL_DEEPSEEK = "https://api.deepseek.com/chat/completions"


class MensajeInferencia(BaseModel):
    role: str = Field(pattern="^(system|user)$")
    content: str = Field(min_length=1, max_length=120_000)


class SolicitudInferencia(BaseModel):
    model: str = Field(pattern="^deepseek-chat$")
    messages: list[MensajeInferencia] = Field(min_length=1, max_length=2)
    temperature: float = Field(ge=0, le=1)
    max_tokens: int = Field(ge=1, le=8192)


@router.post("/deepseek", response_model=Respuesta[dict[str, str]])
async def inferir_con_deepseek(
    body: SolicitudInferencia,
    request: Request,
    profile: ProfileDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
) -> Respuesta[dict[str, str]]:
    """Forward one inference request. Requires login and `documentos.analizar`."""
    ctx.require("documents.analyze")
    config = request.app.state.config
    if not config.deepseek_api_key:
        raise ServiceUnavailableError("DeepSeek is not configured on this server")

    try:
        async with httpx.AsyncClient(timeout=120.0) as cliente:
            response = await cliente.post(
                URL_DEEPSEEK,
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
            contenido = response.json()["choices"][0]["message"]["content"]
            if not isinstance(contenido, str) or not contenido:
                raise ValueError("empty completion")
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
        # Never log full error URLs, payloads, keys, or analyzed text.
        raise ServiceUnavailableError(
            f"DeepSeek inference failed ({type(exc).__name__})",
        ) from exc

    return Respuesta.ok(data={"content": contenido}, message="Inference completed")
