"""Respostas HTTP no formato de proxy do API Gateway e erro padrão {codigo, mensagem}."""
import datetime
import decimal
import json
import os
from dataclasses import dataclass, field
from typing import Any

# Brasil sem horário de verão desde 2019: horário de Brasília = UTC-3.
BRT = datetime.timezone(datetime.timedelta(hours=-3), "BRT")


class ApiError(Exception):
    def __init__(self, status: int, codigo: str, mensagem: str):
        super().__init__(mensagem)
        self.status = status
        self.codigo = codigo
        self.mensagem = mensagem


def bad_request(mensagem: str, codigo: str = "VALIDACAO") -> ApiError:
    return ApiError(400, codigo, mensagem)


def not_found(codigo: str, mensagem: str) -> ApiError:
    return ApiError(404, codigo, mensagem)


def conflict(codigo: str, mensagem: str) -> ApiError:
    return ApiError(409, codigo, mensagem)


@dataclass
class Request:
    method: str
    path: str
    path_params: dict = field(default_factory=dict)
    query: dict = field(default_factory=dict)
    raw_body: Any = None
    user_id: int = 0
    conn: Any = None

    def json(self):
        if self.raw_body in (None, ""):
            raise bad_request("corpo da requisição vazio")
        try:
            return json.loads(self.raw_body)
        except (TypeError, ValueError):
            raise bad_request("corpo da requisição não é um JSON válido")


def _default(o):
    if isinstance(o, decimal.Decimal):
        return float(o)
    if isinstance(o, datetime.datetime):
        if o.tzinfo is not None:
            o = o.astimezone(BRT)
        return o.isoformat()
    if isinstance(o, datetime.date):
        return o.isoformat()
    raise TypeError(f"tipo não serializável: {type(o).__name__}")


def _headers() -> dict:
    return {
        "Content-Type": "application/json; charset=utf-8",
        "Access-Control-Allow-Origin": os.environ.get("CORS_ALLOW_ORIGIN", "*"),
        "Access-Control-Allow-Headers": "Authorization,Content-Type",
        "Access-Control-Allow-Methods": "GET,POST,PUT,DELETE,OPTIONS",
    }


def response(status: int, body: Any = None) -> dict:
    return {
        "statusCode": status,
        "headers": _headers(),
        "body": "" if body is None else json.dumps(body, default=_default, ensure_ascii=False),
    }


def error_response(err: ApiError) -> dict:
    return response(err.status, {"codigo": err.codigo, "mensagem": err.mensagem})
