"""Testes de integração contra um PostgreSQL real.

Usa TEST_DATABASE_URL se definido (CI com service container); senão sobe um
Postgres embutido via pgserver. O banco de teste é recriado a cada execução.
"""
import json
import os
import sys
import tempfile
import time
import uuid
from pathlib import Path

import jwt
import psycopg
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

SECRET = "segredo-de-teste-com-mais-de-32-bytes!!"


@pytest.fixture(scope="session")
def database_url():
    base = os.environ.get("TEST_DATABASE_URL")
    server = None
    if not base:
        import pgserver
        server = pgserver.get_server(Path(tempfile.gettempdir()) / "fitness-pgdata", cleanup_mode="stop")
        base = server.get_uri()

    name = f"fitness_test_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(base, autocommit=True) as admin:
        admin.execute(f'CREATE DATABASE "{name}"')
    url = psycopg.conninfo.make_conninfo(base, dbname=name)
    yield url
    with psycopg.connect(base, autocommit=True) as admin:
        admin.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.fixture(scope="session")
def lambda_mod(database_url):
    os.environ.update(DATABASE_URL=database_url, JWT_SECRET=SECRET, AUTO_MIGRATE="true")
    from fitness import db, main
    db.reset()
    db.get_conn()  # aplica migrations
    return main


@pytest.fixture(autouse=True)
def clean_db(lambda_mod):
    from fitness import db
    conn = db.get_conn()
    conn.execute(
        "TRUNCATE serie, sessao_exercicio, sessao_treino, treino_exercicio, treino, "
        "refeicao_alimento, refeicao RESTART IDENTITY CASCADE"
    )
    yield


def token(user_id=7, exp_offset=3600, secret=SECRET, **extra):
    payload = {"sub": str(user_id), "exp": int(time.time()) + exp_offset, **extra}
    return jwt.encode(payload, secret, algorithm="HS256")


class Api:
    def __init__(self, mod):
        self.mod = mod

    def __call__(self, method, path, body=None, query=None, user=7, headers=None):
        hdrs = {"Authorization": f"Bearer {token(user)}"} if user else {}
        hdrs.update(headers or {})
        event = {
            "httpMethod": method,
            "path": path,
            "headers": hdrs,
            "queryStringParameters": query,
            "body": json.dumps(body) if body is not None and not isinstance(body, str) else body,
            "requestContext": {"stage": "v1"},
        }
        res = self.mod.lambda_handler(event, None)
        res["json"] = json.loads(res["body"]) if res["body"] else None
        return res


@pytest.fixture
def api(lambda_mod):
    return Api(lambda_mod)


@pytest.fixture
def ids(api):
    """ids do catálogo semeado pela migration 002."""
    ex = {e["nome"]: e["id"] for e in api("GET", "/exercicios")["json"]}
    al = {a["nome"]: a["id"] for a in api("GET", "/alimentos")["json"]}
    return {"ex": ex, "al": al}
