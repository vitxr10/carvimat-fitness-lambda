"""Roteamento das 21 rotas do contrato OpenAPI da Lambda Fitness."""
import logging
import re
import time

import psycopg

from . import db
from .auth import get_user_id
from .handlers import catalogo, dieta, sessao, treino
from .http import ApiError, Request, error_response, response

log = logging.getLogger()
log.setLevel(logging.INFO)

_ID = r"(?P<{}>[0-9]+)"

ROUTES = [
    ("GET",    r"/exercicios",                               catalogo.listar_exercicios),
    ("POST",   r"/exercicios",                               catalogo.criar_exercicio),
    ("GET",    r"/treinos",                                  treino.listar_treinos),
    ("POST",   r"/treinos",                                  treino.criar_treino),
    ("GET",    rf"/treinos/{_ID.format('treinoId')}",        treino.obter_treino),
    ("PUT",    rf"/treinos/{_ID.format('treinoId')}",        treino.atualizar_treino),
    ("DELETE", rf"/treinos/{_ID.format('treinoId')}",        treino.excluir_treino),
    ("PUT",    rf"/treinos/{_ID.format('treinoId')}/exercicios", treino.definir_exercicios),
    ("GET",    rf"/treinos/{_ID.format('treinoId')}/progressao", treino.progressao),
    ("GET",    r"/sessoes",                                  sessao.listar_sessoes),
    ("POST",   r"/sessoes",                                  sessao.registrar_sessao),
    ("GET",    rf"/sessoes/{_ID.format('sessaoId')}",        sessao.obter_sessao_rota),
    ("DELETE", rf"/sessoes/{_ID.format('sessaoId')}",        sessao.excluir_sessao),
    ("GET",    r"/alimentos",                                dieta.listar_alimentos),
    ("POST",   r"/alimentos",                                dieta.criar_alimento),
    ("GET",    r"/refeicoes",                                dieta.listar_refeicoes),
    ("POST",   r"/refeicoes",                                dieta.registrar_refeicao),
    ("GET",    rf"/refeicoes/{_ID.format('refeicaoId')}",    dieta.obter_refeicao_rota),
    ("DELETE", rf"/refeicoes/{_ID.format('refeicaoId')}",    dieta.excluir_refeicao),
    ("GET",    r"/resumo-diario",                            dieta.resumo_diario),
]
_COMPILED = [(m, re.compile(f"^{p}$"), h) for m, p, h in ROUTES]


def _normalize_path(event: dict) -> str:
    path = event.get("path") or event.get("rawPath") or "/"
    stage = (event.get("requestContext") or {}).get("stage")
    # Com domínio customizado/HTTP API o stage pode vir no path.
    if stage and path.startswith(f"/{stage}/"):
        path = path[len(stage) + 1:]
    return path.rstrip("/") or "/"


def _method(event: dict) -> str:
    return (event.get("httpMethod")
            or (event.get("requestContext") or {}).get("http", {}).get("method")
            or "").upper()


def resolve(method: str, path: str):
    path_exists = False
    for m, rx, handler in _COMPILED:
        match = rx.match(path)
        if match:
            path_exists = True
            if m == method:
                return handler, match.groupdict()
    if path_exists:
        raise ApiError(405, "METODO_NAO_PERMITIDO", f"método {method} não suportado em {path}")
    raise ApiError(404, "ROTA_NAO_ENCONTRADA", f"rota {path} não existe")


def _run(handler, req: Request):
    """Uma requisição = uma transação. Refaz uma vez se a conexão caiu entre invocações."""
    for attempt in (1, 2):
        req.conn = db.get_conn(fresh=attempt == 2)
        try:
            with req.conn.transaction():
                return handler(req)
        except psycopg.OperationalError:
            if attempt == 2:
                raise
            log.warning("conexão com o banco perdida; reconectando")


def lambda_handler(event, context):
    started = time.monotonic()
    method, path = _method(event), _normalize_path(event)
    user_id = None
    try:
        if method == "OPTIONS":
            result = response(204)
        else:
            handler, params = resolve(method, path)
            user_id = get_user_id(event)
            req = Request(
                method=method,
                path=path,
                path_params=params,
                query=event.get("queryStringParameters") or {},
                raw_body=event.get("body"),
                user_id=user_id,
            )
            if event.get("isBase64Encoded") and req.raw_body:
                import base64
                req.raw_body = base64.b64decode(req.raw_body).decode("utf-8")
            result = _run(handler, req)
    except ApiError as e:
        result = error_response(e)
    except (psycopg.errors.CheckViolation, psycopg.errors.NotNullViolation,
            psycopg.errors.NumericValueOutOfRange, psycopg.errors.InvalidTextRepresentation):
        log.exception("violação de restrição não prevista na validação")
        result = error_response(ApiError(400, "VALIDACAO", "dados inválidos"))
    except Exception:
        log.exception("erro inesperado")
        result = error_response(ApiError(500, "ERRO_INTERNO", "erro interno"))

    # Nunca logar body: falas podem conter dados de saúde (LGPD).
    log.info("%s %s -> %s user=%s %.0fms", method, path, result["statusCode"], user_id,
             (time.monotonic() - started) * 1000)
    return result
