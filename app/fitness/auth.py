"""Resolve o user_id da requisição. Nunca vem do body nem da URL.

Ordem:
1. Contexto de um authorizer do API Gateway, se um for configurado no futuro
   (requestContext.authorizer.user_id ou claims[JWT_USER_CLAIM]).
2. Header Authorization: Bearer <JWT HS256> emitido pela Lambda User,
   validado com o segredo compartilhado JWT_SECRET.
"""
import os

import jwt

from .http import ApiError


def _unauthorized(mensagem: str = "token ausente ou inválido") -> ApiError:
    return ApiError(401, "NAO_AUTORIZADO", mensagem)


def _header(event: dict, name: str):
    for k, v in (event.get("headers") or {}).items():
        if k.lower() == name:
            return v
    return None


def _to_user_id(value) -> int:
    try:
        uid = int(value)
    except (TypeError, ValueError):
        raise _unauthorized()
    if uid <= 0:
        raise _unauthorized()
    return uid


def get_user_id(event: dict) -> int:
    claim = os.environ.get("JWT_USER_CLAIM", "sub")

    authorizer = (event.get("requestContext") or {}).get("authorizer") or {}
    from_authorizer = authorizer.get("user_id") or (authorizer.get("claims") or {}).get(claim)
    if from_authorizer is not None:
        return _to_user_id(from_authorizer)

    auth = _header(event, "authorization") or ""
    scheme, _, token = auth.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise _unauthorized()

    secret = os.environ.get("JWT_SECRET")
    if not secret:
        raise ApiError(500, "CONFIGURACAO", "JWT_SECRET não configurado")

    try:
        payload = jwt.decode(
            token.strip(),
            secret,
            algorithms=["HS256"],
            options={"require": ["exp", claim]},
        )
    except jwt.ExpiredSignatureError:
        raise _unauthorized("token expirado")
    except jwt.PyJWTError:
        raise _unauthorized()
    return _to_user_id(payload.get(claim))
