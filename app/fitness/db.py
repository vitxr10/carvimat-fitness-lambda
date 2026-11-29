"""Conexão com o PostgreSQL (Supabase/Neon) e migrations versionadas.

- Uma conexão por container, reaproveitada entre invocações.
- prepare_threshold=None: compatível com o pooler em modo transaction
  (PgBouncer/Supavisor/Neon pooler), que não suporta prepared statements.
- Migrations em fitness/migrations/*.sql, aplicadas em ordem no cold start
  (AUTO_MIGRATE=true), protegidas por advisory lock contra containers concorrentes.
"""
import logging
import os
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

log = logging.getLogger(__name__)

MIGRATIONS_DIR = Path(__file__).parent / "migrations"
_MIGRATION_LOCK_ID = 727_001  # arbitrário, só precisa ser único no banco

_conn = None
_migrated = False


def connect() -> psycopg.Connection:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL não configurado")
    return psycopg.connect(
        url,
        autocommit=True,  # transações explícitas com conn.transaction()
        row_factory=dict_row,
        prepare_threshold=None,
        connect_timeout=5,
    )


def get_conn(fresh: bool = False) -> psycopg.Connection:
    global _conn, _migrated
    if fresh or _conn is None or _conn.closed or _conn.broken:
        if _conn is not None and not _conn.closed:
            try:
                _conn.close()
            except Exception:  # pragma: no cover
                pass
        _conn = connect()
    if not _migrated and os.environ.get("AUTO_MIGRATE", "true").lower() == "true":
        migrate(_conn)
        _migrated = True
    return _conn


def reset() -> None:
    """Usado pelos testes para forçar nova conexão/migração."""
    global _conn, _migrated
    if _conn is not None and not _conn.closed:
        _conn.close()
    _conn = None
    _migrated = False


def migrate(conn: psycopg.Connection) -> list:
    applied_now = []
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (_MIGRATION_LOCK_ID,))
        conn.execute(
            "CREATE TABLE IF NOT EXISTS fitness_schema_migrations ("
            " versao TEXT PRIMARY KEY,"
            " aplicada_em TIMESTAMPTZ NOT NULL DEFAULT now())"
        )
        done = {r["versao"] for r in conn.execute("SELECT versao FROM fitness_schema_migrations")}
        for file in sorted(MIGRATIONS_DIR.glob("*.sql")):
            if file.stem in done:
                continue
            log.info("aplicando migration %s", file.name)
            conn.execute(file.read_text(encoding="utf-8"))
            conn.execute("INSERT INTO fitness_schema_migrations (versao) VALUES (%s)", (file.stem,))
            applied_now.append(file.stem)
    return applied_now
