"""Sessões de treino (execução): sessão + exercícios + séries."""
from .. import validation as v
from ..http import Request, bad_request, not_found, response
from .catalogo import garantir_exercicios
from .treino import buscar_treino


def _sessao_nao_encontrada():
    return not_found("SESSAO_NAO_ENCONTRADA", "sessão não encontrada")


def obter_sessao(conn, sessao_id: int, user_id: int) -> dict:
    sessao = conn.execute(
        "SELECT id, treino_id, data FROM sessao_treino WHERE id = %s AND usuario_id = %s",
        (sessao_id, user_id),
    ).fetchone()
    if sessao is None:
        raise _sessao_nao_encontrada()
    exercicios = conn.execute(
        """SELECT sx.id, sx.exercicio_id, e.nome AS exercicio_nome,
                  sx.treino_exercicio_id, sx.ordem
             FROM sessao_exercicio sx
             JOIN exercicio e ON e.id = sx.exercicio_id
            WHERE sx.sessao_id = %s
            ORDER BY sx.ordem""",
        (sessao_id,),
    ).fetchall()
    series = conn.execute(
        """SELECT s.id, s.sessao_exercicio_id, s.numero, s.carga_kg, s.repeticoes
             FROM serie s
             JOIN sessao_exercicio sx ON sx.id = s.sessao_exercicio_id
            WHERE sx.sessao_id = %s
            ORDER BY s.sessao_exercicio_id, s.numero""",
        (sessao_id,),
    ).fetchall()
    por_exercicio = {}
    for s in series:
        por_exercicio.setdefault(s.pop("sessao_exercicio_id"), []).append(s)
    for ex in exercicios:
        ex["series"] = por_exercicio.get(ex["id"], [])
    return {**sessao, "exercicios": exercicios}


def listar_sessoes(req: Request):
    treino_id = v.query_int(req.query, "treinoId")
    de, ate = v.query_date(req.query, "de"), v.query_date(req.query, "ate")
    if de and ate and de > ate:
        raise bad_request("'de' deve ser anterior ou igual a 'ate'")
    rows = req.conn.execute(
        """SELECT id, treino_id, data FROM sessao_treino
            WHERE usuario_id = %(user)s
              AND (%(treino)s::bigint IS NULL OR treino_id = %(treino)s::bigint)
              AND (%(de)s::date IS NULL OR data >= %(de)s::date)
              AND (%(ate)s::date IS NULL OR data <= %(ate)s::date)
            ORDER BY data DESC, id DESC""",
        {"user": req.user_id, "treino": treino_id, "de": de, "ate": ate},
    ).fetchall()
    return response(200, rows)


def _ler_sessao_input(body: dict):
    treino_id = v.integer(body, "treino_id", minimum=1)
    data = v.date_field(body, "data")
    exercicios = v.require_list(body.get("exercicios"), "exercicios", min_items=1)
    parsed, ordens = [], set()
    for i, ex in enumerate(exercicios):
        ex = v.require_object(ex, f"exercicios[{i}]")
        ordem = v.integer(ex, "ordem", minimum=1, maximum=100)
        if ordem in ordens:
            raise bad_request(f"ordem {ordem} repetida na sessão")
        ordens.add(ordem)
        series, numeros = [], set()
        for j, s in enumerate(v.require_list(ex.get("series"), f"exercicios[{i}].series", min_items=1)):
            s = v.require_object(s, f"exercicios[{i}].series[{j}]")
            numero = v.integer(s, "numero", minimum=1, maximum=50)
            if numero in numeros:
                raise bad_request(f"série {numero} repetida no exercício de ordem {ordem}")
            numeros.add(numero)
            series.append((numero,
                           v.number(s, "carga_kg", minimum=0, maximum=2000),
                           v.integer(s, "repeticoes", minimum=1, maximum=1000)))
        parsed.append({
            "exercicio_id": v.integer(ex, "exercicio_id", minimum=1),
            "treino_exercicio_id": v.integer(ex, "treino_exercicio_id", required=False, minimum=1),
            "ordem": ordem,
            "series": series,
        })
    return treino_id, data, parsed


def registrar_sessao(req: Request):
    """Grava o agregado inteiro numa transação (tool MCP register_exercise_progress).

    Se treino_exercicio_id vier nulo e o exercício fizer parte do plano do treino,
    o vínculo plano × feito é preenchido automaticamente.
    """
    treino_id, data, exercicios = _ler_sessao_input(v.require_object(req.json()))
    buscar_treino(req.conn, treino_id, req.user_id)
    garantir_exercicios(req.conn, [e["exercicio_id"] for e in exercicios])

    plano = {
        r["id"]: r["exercicio_id"]
        for r in req.conn.execute(
            "SELECT id, exercicio_id FROM treino_exercicio WHERE treino_id = %s", (treino_id,)
        ).fetchall()
    }
    plano_por_exercicio = {ex_id: te_id for te_id, ex_id in plano.items()}
    for e in exercicios:
        te_id = e["treino_exercicio_id"]
        if te_id is None:
            e["treino_exercicio_id"] = plano_por_exercicio.get(e["exercicio_id"])
        elif te_id not in plano:
            raise bad_request(f"treino_exercicio_id {te_id} não pertence ao treino {treino_id}")

    sessao_id = req.conn.execute(
        "INSERT INTO sessao_treino (treino_id, usuario_id, data) VALUES (%s, %s, %s) RETURNING id",
        (treino_id, req.user_id, data),
    ).fetchone()["id"]
    for e in exercicios:
        sx_id = req.conn.execute(
            """INSERT INTO sessao_exercicio (sessao_id, exercicio_id, treino_exercicio_id, ordem)
               VALUES (%s, %s, %s, %s) RETURNING id""",
            (sessao_id, e["exercicio_id"], e["treino_exercicio_id"], e["ordem"]),
        ).fetchone()["id"]
        with req.conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO serie (sessao_exercicio_id, numero, carga_kg, repeticoes) VALUES (%s, %s, %s, %s)",
                [(sx_id, *s) for s in e["series"]],
            )
    return response(201, obter_sessao(req.conn, sessao_id, req.user_id))


def obter_sessao_rota(req: Request):
    return response(200, obter_sessao(req.conn, v.path_id(req.path_params, "sessaoId"), req.user_id))


def excluir_sessao(req: Request):
    row = req.conn.execute(
        "DELETE FROM sessao_treino WHERE id = %s AND usuario_id = %s RETURNING id",
        (v.path_id(req.path_params, "sessaoId"), req.user_id),
    ).fetchone()
    if row is None:
        raise _sessao_nao_encontrada()
    return response(204)
