"""Catálogo de alimentos, refeições e resumo diário.

Calorias e macros nunca são gravados: saem de valor_100g × quantidade_g / 100.
"Dia" = dia no horário de Brasília (America/Sao_Paulo).
"""
from decimal import ROUND_HALF_UP, Decimal

from .. import validation as v
from ..http import Request, conflict, not_found, response

TIPOS = ("cafe_da_manha", "almoco", "lanche", "jantar", "ceia", "pre_treino", "pos_treino")
MACROS = ("kcal", "proteina_g", "carbo_g", "gordura_g")
_COLUNA = {"kcal": "kcal_100g", "proteina_g": "proteina_g", "carbo_g": "carbo_g", "gordura_g": "gordura_g"}
LIMITE_BUSCA = 200

# Intervalo [00:00, 24:00) do dia no fuso de Brasília. NULL = hoje.
_DIA_SQL = "COALESCE(%(data)s::date, (now() AT TIME ZONE 'America/Sao_Paulo')::date)"
_FILTRO_DIA = (
    f"r.data_hora >= ({_DIA_SQL})::timestamp AT TIME ZONE 'America/Sao_Paulo' "
    f"AND r.data_hora < ({_DIA_SQL} + 1)::timestamp AT TIME ZONE 'America/Sao_Paulo'"
)


def _r1(x: Decimal) -> Decimal:
    return x.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def _zero() -> dict:
    return {m: Decimal(0) for m in MACROS}


def _montar_refeicoes(refeicoes: list, itens: list) -> list:
    por_refeicao = {}
    for it in itens:
        q = Decimal(it["quantidade_g"])
        macros = {m: Decimal(it.pop(_COLUNA[m])) * q / 100 for m in MACROS}
        por_refeicao.setdefault(it.pop("refeicao_id"), []).append((it, macros))
    out = []
    for r in refeicoes:
        totais = _zero()
        lista = []
        for it, macros in por_refeicao.get(r["id"], []):
            for m in MACROS:
                totais[m] += macros[m]
            lista.append({**it, "macros": {m: _r1(macros[m]) for m in MACROS}})
        out.append({**r, "itens": lista, "totais": {m: _r1(totais[m]) for m in MACROS}})
    return out


_ITENS_SQL = """
    SELECT ra.id, ra.refeicao_id, ra.alimento_id, a.nome AS alimento_nome, ra.quantidade_g,
           a.kcal_100g, a.proteina_g, a.carbo_g, a.gordura_g
      FROM refeicao_alimento ra
      JOIN alimento a ON a.id = ra.alimento_id
     WHERE ra.refeicao_id = ANY(%s)
     ORDER BY ra.refeicao_id, ra.id"""


def obter_refeicao(conn, refeicao_id: int, user_id: int) -> dict:
    ref = conn.execute(
        "SELECT id, data_hora, tipo FROM refeicao WHERE id = %s AND usuario_id = %s",
        (refeicao_id, user_id),
    ).fetchone()
    if ref is None:
        raise not_found("REFEICAO_NAO_ENCONTRADA", "refeição não encontrada")
    itens = conn.execute(_ITENS_SQL, ([refeicao_id],)).fetchall()
    return _montar_refeicoes([ref], itens)[0]


# ---------- alimentos ----------

def listar_alimentos(req: Request):
    nome = v.query_str(req.query, "nome")
    cols = "id, nome, kcal_100g, proteina_g, carbo_g, gordura_g"
    if nome:
        rows = req.conn.execute(
            f"SELECT {cols} FROM alimento WHERE nome ILIKE %s ORDER BY nome LIMIT %s",
            (v.like_pattern(nome), LIMITE_BUSCA),
        ).fetchall()
    else:
        rows = req.conn.execute(f"SELECT {cols} FROM alimento ORDER BY nome LIMIT %s",
                                (LIMITE_BUSCA,)).fetchall()
    return response(200, rows)


def criar_alimento(req: Request):
    body = v.require_object(req.json())
    nome = v.string(body, "nome")
    valores = (
        v.number(body, "kcal_100g", maximum=1000),
        v.number(body, "proteina_g", maximum=100),
        v.number(body, "carbo_g", maximum=100),
        v.number(body, "gordura_g", maximum=100),
    )
    row = req.conn.execute(
        """INSERT INTO alimento (nome, kcal_100g, proteina_g, carbo_g, gordura_g)
           VALUES (%s, %s, %s, %s, %s)
           ON CONFLICT ((lower(nome))) DO NOTHING
           RETURNING id, nome, kcal_100g, proteina_g, carbo_g, gordura_g""",
        (nome, *valores),
    ).fetchone()
    if row is None:
        raise conflict("ALIMENTO_JA_EXISTE", f"alimento '{nome}' já cadastrado")
    return response(201, row)


# ---------- refeições ----------

def listar_refeicoes(req: Request):
    data = v.query_date(req.query, "data")
    refeicoes = req.conn.execute(
        f"""SELECT r.id, r.data_hora, r.tipo FROM refeicao r
             WHERE r.usuario_id = %(user)s AND {_FILTRO_DIA}
             ORDER BY r.data_hora, r.id""",
        {"user": req.user_id, "data": data},
    ).fetchall()
    itens = req.conn.execute(_ITENS_SQL, ([r["id"] for r in refeicoes],)).fetchall() if refeicoes else []
    return response(200, _montar_refeicoes(refeicoes, itens))


def registrar_refeicao(req: Request):
    """Grava refeição + itens numa transação (tool MCP register_meal)."""
    body = v.require_object(req.json())
    data_hora = v.datetime_field(body, "data_hora")
    tipo = v.choice(body, "tipo", TIPOS)
    itens = []
    for i, it in enumerate(v.require_list(body.get("itens"), "itens", min_items=1)):
        it = v.require_object(it, f"itens[{i}]")
        itens.append((v.integer(it, "alimento_id", minimum=1),
                      v.number(it, "quantidade_g", minimum=0, maximum=10000, exclusive_min=True)))

    ids = sorted({a for a, _ in itens})
    found = {r["id"] for r in req.conn.execute(
        "SELECT id FROM alimento WHERE id = ANY(%s)", (ids,)).fetchall()}
    missing = [i for i in ids if i not in found]
    if missing:
        raise not_found("ALIMENTO_NAO_ENCONTRADO",
                        f"alimento(s) não encontrado(s): {', '.join(map(str, missing))}")

    ref_id = req.conn.execute(
        "INSERT INTO refeicao (usuario_id, data_hora, tipo) VALUES (%s, %s, %s) RETURNING id",
        (req.user_id, data_hora, tipo),
    ).fetchone()["id"]
    with req.conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO refeicao_alimento (refeicao_id, alimento_id, quantidade_g) VALUES (%s, %s, %s)",
            [(ref_id, a, q) for a, q in itens],
        )
    return response(201, obter_refeicao(req.conn, ref_id, req.user_id))


def obter_refeicao_rota(req: Request):
    return response(200, obter_refeicao(req.conn, v.path_id(req.path_params, "refeicaoId"), req.user_id))


def excluir_refeicao(req: Request):
    row = req.conn.execute(
        "DELETE FROM refeicao WHERE id = %s AND usuario_id = %s RETURNING id",
        (v.path_id(req.path_params, "refeicaoId"), req.user_id),
    ).fetchone()
    if row is None:
        raise not_found("REFEICAO_NAO_ENCONTRADA", "refeição não encontrada")
    return response(204)


def resumo_diario(req: Request):
    data = v.query_date(req.query, "data", required=True)
    row = req.conn.execute(
        f"""SELECT COUNT(DISTINCT r.id) AS total_refeicoes,
                   COALESCE(SUM(a.kcal_100g  * ra.quantidade_g / 100), 0) AS kcal,
                   COALESCE(SUM(a.proteina_g * ra.quantidade_g / 100), 0) AS proteina_g,
                   COALESCE(SUM(a.carbo_g    * ra.quantidade_g / 100), 0) AS carbo_g,
                   COALESCE(SUM(a.gordura_g  * ra.quantidade_g / 100), 0) AS gordura_g
              FROM refeicao r
              LEFT JOIN refeicao_alimento ra ON ra.refeicao_id = r.id
              LEFT JOIN alimento a ON a.id = ra.alimento_id
             WHERE r.usuario_id = %(user)s AND {_FILTRO_DIA}""",
        {"user": req.user_id, "data": data},
    ).fetchone()
    return response(200, {
        "data": data,
        "total_refeicoes": row["total_refeicoes"],
        "totais": {m: _r1(Decimal(row[m])) for m in MACROS},
    })
