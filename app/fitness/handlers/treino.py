"""Treinos (fichas), exercícios do plano e progressão."""
import psycopg

from .. import validation as v
from ..http import Request, bad_request, conflict, not_found, response
from .catalogo import garantir_exercicios


def _treino_nao_encontrado():
    return not_found("TREINO_NAO_ENCONTRADO", "treino não encontrado")


def buscar_treino(conn, treino_id: int, user_id: int, lock: bool = False) -> dict:
    sql = "SELECT id, nome, descricao FROM treino WHERE id = %s AND usuario_id = %s"
    if lock:
        sql += " FOR UPDATE"
    row = conn.execute(sql, (treino_id, user_id)).fetchone()
    if row is None:
        raise _treino_nao_encontrado()
    return row


def _detalhe(conn, treino: dict) -> dict:
    exercicios = conn.execute(
        """SELECT te.id, te.exercicio_id, e.nome AS exercicio_nome,
                  te.ordem, te.series_alvo, te.reps_alvo
             FROM treino_exercicio te
             JOIN exercicio e ON e.id = te.exercicio_id
            WHERE te.treino_id = %s
            ORDER BY te.ordem""",
        (treino["id"],),
    ).fetchall()
    return {**treino, "exercicios": exercicios}


def _ler_treino_input(req: Request):
    body = v.require_object(req.json())
    return v.string(body, "nome", max_len=60), v.string(body, "descricao", required=False, max_len=300)


def listar_treinos(req: Request):
    rows = req.conn.execute(
        "SELECT id, nome, descricao FROM treino WHERE usuario_id = %s ORDER BY nome",
        (req.user_id,),
    ).fetchall()
    return response(200, rows)


def criar_treino(req: Request):
    nome, descricao = _ler_treino_input(req)
    row = req.conn.execute(
        """INSERT INTO treino (usuario_id, nome, descricao) VALUES (%s, %s, %s)
           ON CONFLICT (usuario_id, (lower(nome))) DO NOTHING
           RETURNING id, nome, descricao""",
        (req.user_id, nome, descricao),
    ).fetchone()
    if row is None:
        raise conflict("TREINO_JA_EXISTE", f"você já tem um treino chamado '{nome}'")
    return response(201, row)


def obter_treino(req: Request):
    treino = buscar_treino(req.conn, v.path_id(req.path_params, "treinoId"), req.user_id)
    return response(200, _detalhe(req.conn, treino))


def atualizar_treino(req: Request):
    treino_id = v.path_id(req.path_params, "treinoId")
    nome, descricao = _ler_treino_input(req)
    try:
        row = req.conn.execute(
            """UPDATE treino SET nome = %s, descricao = %s
                WHERE id = %s AND usuario_id = %s
            RETURNING id, nome, descricao""",
            (nome, descricao, treino_id, req.user_id),
        ).fetchone()
    except psycopg.errors.UniqueViolation:
        raise conflict("TREINO_JA_EXISTE", f"você já tem um treino chamado '{nome}'")
    if row is None:
        raise _treino_nao_encontrado()
    return response(200, row)


def excluir_treino(req: Request):
    treino_id = v.path_id(req.path_params, "treinoId")
    buscar_treino(req.conn, treino_id, req.user_id, lock=True)
    tem_sessao = req.conn.execute(
        "SELECT 1 FROM sessao_treino WHERE treino_id = %s LIMIT 1", (treino_id,)
    ).fetchone()
    if tem_sessao:
        raise conflict("TREINO_COM_SESSOES",
                       "o treino tem sessões registradas; exclua as sessões antes")
    req.conn.execute("DELETE FROM treino WHERE id = %s", (treino_id,))
    return response(204)


def definir_exercicios(req: Request):
    """Substitui o plano. Mantém o id dos exercícios que continuam no treino,
    para não perder o vínculo plano × feito das sessões antigas."""
    treino_id = v.path_id(req.path_params, "treinoId")
    treino = buscar_treino(req.conn, treino_id, req.user_id, lock=True)
    itens = v.require_list(req.json(), "corpo")

    novos, ordens = {}, set()
    for i, item in enumerate(itens):
        item = v.require_object(item, f"item {i + 1}")
        ex_id = v.integer(item, "exercicio_id", minimum=1)
        ordem = v.integer(item, "ordem", minimum=1, maximum=100)
        if ex_id in novos:
            raise bad_request(f"exercicio_id {ex_id} repetido no treino")
        if ordem in ordens:
            raise bad_request(f"ordem {ordem} repetida no treino")
        ordens.add(ordem)
        novos[ex_id] = (ordem,
                        v.integer(item, "series_alvo", required=False, minimum=1, maximum=50),
                        v.integer(item, "reps_alvo", required=False, minimum=1, maximum=1000))
    garantir_exercicios(req.conn, novos.keys())

    req.conn.execute(
        "DELETE FROM treino_exercicio WHERE treino_id = %s AND NOT (exercicio_id = ANY(%s))",
        (treino_id, list(novos.keys())),
    )
    if novos:
        with req.conn.cursor() as cur:
            cur.executemany(
                """INSERT INTO treino_exercicio (treino_id, exercicio_id, ordem, series_alvo, reps_alvo)
                   VALUES (%s, %s, %s, %s, %s)
                   ON CONFLICT (treino_id, exercicio_id) DO UPDATE
                      SET ordem = EXCLUDED.ordem,
                          series_alvo = EXCLUDED.series_alvo,
                          reps_alvo = EXCLUDED.reps_alvo""",
                [(treino_id, ex_id, *vals) for ex_id, vals in novos.items()],
            )
    return response(200, _detalhe(req.conn, treino))


def progressao(req: Request):
    treino_id = v.path_id(req.path_params, "treinoId")
    buscar_treino(req.conn, treino_id, req.user_id)
    exercicio_id = v.query_int(req.query, "exercicioId")
    de, ate = v.query_date(req.query, "de"), v.query_date(req.query, "ate")
    if de and ate and de > ate:
        raise bad_request("'de' deve ser anterior ou igual a 'ate'")
    rows = req.conn.execute(
        """SELECT st.data, e.id AS exercicio_id, e.nome AS exercicio_nome,
                  MAX(s.carga_kg) AS carga_max,
                  SUM(s.carga_kg * s.repeticoes) AS volume
             FROM sessao_treino st
             JOIN sessao_exercicio sx ON sx.sessao_id = st.id
             JOIN serie s ON s.sessao_exercicio_id = sx.id
             JOIN exercicio e ON e.id = sx.exercicio_id
            WHERE st.treino_id = %(treino)s
              AND st.usuario_id = %(user)s
              AND (%(ex)s::bigint IS NULL OR e.id = %(ex)s::bigint)
              AND (%(de)s::date IS NULL OR st.data >= %(de)s::date)
              AND (%(ate)s::date IS NULL OR st.data <= %(ate)s::date)
            GROUP BY st.data, e.id, e.nome
            ORDER BY st.data, e.nome""",
        {"treino": treino_id, "user": req.user_id, "ex": exercicio_id, "de": de, "ate": ate},
    ).fetchall()
    return response(200, rows)
