"""Catálogo global de exercícios."""
from .. import validation as v
from ..http import Request, conflict, not_found, response

LIMITE_BUSCA = 200


def listar_exercicios(req: Request):
    nome = v.query_str(req.query, "nome")
    if nome:
        rows = req.conn.execute(
            "SELECT id, nome FROM exercicio WHERE nome ILIKE %s ORDER BY nome LIMIT %s",
            (v.like_pattern(nome), LIMITE_BUSCA),
        ).fetchall()
    else:
        rows = req.conn.execute(
            "SELECT id, nome FROM exercicio ORDER BY nome LIMIT %s", (LIMITE_BUSCA,)
        ).fetchall()
    return response(200, rows)


def criar_exercicio(req: Request):
    body = v.require_object(req.json())
    nome = v.string(body, "nome")
    row = req.conn.execute(
        "INSERT INTO exercicio (nome) VALUES (%s) "
        "ON CONFLICT ((lower(nome))) DO NOTHING RETURNING id, nome",
        (nome,),
    ).fetchone()
    if row is None:
        raise conflict("EXERCICIO_JA_EXISTE", f"exercício '{nome}' já cadastrado")
    return response(201, row)


def garantir_exercicios(conn, ids) -> dict:
    """Confirma que os exercícios existem; devolve {id: nome}."""
    ids = sorted(set(ids))
    if not ids:
        return {}
    rows = conn.execute("SELECT id, nome FROM exercicio WHERE id = ANY(%s)", (ids,)).fetchall()
    found = {r["id"]: r["nome"] for r in rows}
    missing = [i for i in ids if i not in found]
    if missing:
        raise not_found("EXERCICIO_NAO_ENCONTRADO",
                        f"exercício(s) não encontrado(s): {', '.join(map(str, missing))}")
    return found
