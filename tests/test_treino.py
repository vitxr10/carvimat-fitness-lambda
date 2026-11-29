def criar_a1(api, ids, user=7):
    t = api("POST", "/treinos", {"nome": "A1", "descricao": "Pernas (quadríceps)"}, user=user)
    assert t["statusCode"] == 201
    plano = [
        {"exercicio_id": ids["ex"]["Agachamento livre"], "ordem": 1, "series_alvo": 4, "reps_alvo": 8},
        {"exercicio_id": ids["ex"]["Leg press"], "ordem": 2, "series_alvo": 4, "reps_alvo": 10},
        {"exercicio_id": ids["ex"]["Cadeira extensora"], "ordem": 3, "series_alvo": 3, "reps_alvo": 12},
    ]
    r = api("PUT", f"/treinos/{t['json']['id']}/exercicios", plano, user=user)
    assert r["statusCode"] == 200, r
    return r["json"]


def test_catalogo_busca_e_conflito(api):
    r = api("GET", "/exercicios", query={"nome": "leg"})
    assert [e["nome"] for e in r["json"]] == ["Leg press"]
    assert api("POST", "/exercicios", {"nome": "  Remada   curvada "})["json"]["nome"] == "Remada curvada"
    r = api("POST", "/exercicios", {"nome": "LEG PRESS"})
    assert r["statusCode"] == 409 and r["json"]["codigo"] == "EXERCICIO_JA_EXISTE"
    assert api("GET", "/exercicios", query={"nome": "%"})["json"] == []


def test_crud_treino(api):
    r = api("POST", "/treinos", {"nome": "B1"})
    assert r["statusCode"] == 201
    tid = r["json"]["id"]
    assert api("POST", "/treinos", {"nome": "b1"})["statusCode"] == 409
    assert api("POST", "/treinos", {"nome": "b1"}, user=8)["statusCode"] == 201  # outro usuário
    r = api("PUT", f"/treinos/{tid}", {"nome": "B2", "descricao": "Peito"})
    assert r["json"] == {"id": tid, "nome": "B2", "descricao": "Peito"}
    assert [t["nome"] for t in api("GET", "/treinos")["json"]] == ["B2"]
    assert api("DELETE", f"/treinos/{tid}")["statusCode"] == 204
    assert api("GET", f"/treinos/{tid}")["statusCode"] == 404


def test_treino_de_outro_usuario_e_404(api):
    tid = api("POST", "/treinos", {"nome": "A1"})["json"]["id"]
    assert api("GET", f"/treinos/{tid}", user=99)["statusCode"] == 404
    assert api("DELETE", f"/treinos/{tid}", user=99)["statusCode"] == 404


def test_definir_exercicios_preserva_ids(api, ids):
    a1 = criar_a1(api, ids)
    assert [e["exercicio_nome"] for e in a1["exercicios"]] == ["Agachamento livre", "Leg press", "Cadeira extensora"]
    leg_id = a1["exercicios"][1]["id"]
    # troca ordem, remove agachamento, adiciona flexora
    novo = [
        {"exercicio_id": ids["ex"]["Leg press"], "ordem": 1, "series_alvo": 5, "reps_alvo": 8},
        {"exercicio_id": ids["ex"]["Cadeira extensora"], "ordem": 2},
        {"exercicio_id": ids["ex"]["Cadeira flexora"], "ordem": 3},
    ]
    r = api("PUT", f"/treinos/{a1['id']}/exercicios", novo)
    ex = r["json"]["exercicios"]
    assert [e["exercicio_nome"] for e in ex] == ["Leg press", "Cadeira extensora", "Cadeira flexora"]
    assert ex[0]["id"] == leg_id and ex[0]["series_alvo"] == 5
    # lista vazia limpa o plano
    assert api("PUT", f"/treinos/{a1['id']}/exercicios", [])["json"]["exercicios"] == []


def test_definir_exercicios_validacoes(api, ids):
    tid = api("POST", "/treinos", {"nome": "A1"})["json"]["id"]
    leg = ids["ex"]["Leg press"]
    r = api("PUT", f"/treinos/{tid}/exercicios", [{"exercicio_id": leg, "ordem": 1}, {"exercicio_id": leg, "ordem": 2}])
    assert r["statusCode"] == 400
    r = api("PUT", f"/treinos/{tid}/exercicios", [{"exercicio_id": 99999, "ordem": 1}])
    assert r["statusCode"] == 404 and r["json"]["codigo"] == "EXERCICIO_NAO_ENCONTRADO"
    r = api("PUT", f"/treinos/{tid}/exercicios", [{"exercicio_id": leg, "ordem": 0}])
    assert r["statusCode"] == 400
