"""Proxy temporal de inferencia DeepSeek para validaciones locales.

El contenido de los mensajes se reenvia a un proveedor externo. La llave vive
solo en el backend y no se registra ni se devuelve al cliente.
"""

from __future__ import annotations

import httpx
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.adapters.http.deps import contexto_auditoria, requiere_perfil
from app.adapters.http.responses import Respuesta
from app.application.audit.contexto import AuditContext
from app.application.dto.perfil import PerfilDTO
from app.domain.errors import ServicioNoDisponibleError

router = APIRouter(prefix="/api/v1/inferencia", tags=["inferencia"])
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
    perfil: PerfilDTO = Depends(requiere_perfil),
    ctx: AuditContext = Depends(contexto_auditoria),
) -> Respuesta[dict[str, str]]:
    """Reenvia una sola inferencia. Requiere login y `documentos.analizar`."""
    ctx.exige("documentos.analizar")
    config = request.app.state.config
    if not config.deepseek_api_key:
        raise ServicioNoDisponibleError("DeepSeek is not configured on this server")

    try:
        async with httpx.AsyncClient(timeout=120.0) as cliente:
            respuesta = await cliente.post(
                URL_DEEPSEEK,
                headers={"Authorization": f"Bearer {config.deepseek_api_key}"},
                json={
                    "model": body.model,
                    "messages": [mensaje.model_dump() for mensaje in body.messages],
                    "temperature": body.temperature,
                    "max_tokens": body.max_tokens,
                    "response_format": {"type": "json_object"},
                    "stream": False,
                },
            )
            respuesta.raise_for_status()
            contenido = respuesta.json()["choices"][0]["message"]["content"]
            if not isinstance(contenido, str) or not contenido:
                raise ValueError("empty completion")
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
        # No registrar URL completa de errores, payload, llave ni texto analizado.
        raise ServicioNoDisponibleError(
            f"DeepSeek inference failed ({type(exc).__name__})",
        ) from exc

    return Respuesta.ok(data={"content": contenido}, mensaje="Inference completed")
