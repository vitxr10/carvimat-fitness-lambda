from test_treino import criar_a1


def sessao(a1, ids, data, carga_leg, extras=True):
    exercicios = [{
        "exercicio_id": ids["ex"]["Leg press"], "ordem": 1,
        "series": [{"numero": 1, "carga_kg": carga_leg, "repeticoes": 9},
                   {"numero": 2, "carga_kg": carga_leg, "repeticoes": 8}],
    }]
    if extras:
        exercicios.append({"exercicio_id": ids["ex"]["Cadeira extensora"], "ordem": 2,
                           "series": [{"numero": 1, "carga_kg": 50, "repeticoes": 12}]})
    return {"treino_id": a1["id"], "data": data, "exercicios": exercicios}


def test_registrar_sessao_e_vinculo_automatico_com_plano(api, ids):
    a1 = criar_a1(api, ids)
    r = api("POST", "/sessoes", sessao(a1, ids, "2026-11-27", 200))
    assert r["statusCode"] == 201, r
    s = r["json"]
    assert s["data"] == "2026-11-27"
    leg = s["exercicios"][0]
    assert leg["exercicio_nome"] == "Leg press"
    assert leg["treino_exercicio_id"] == a1["exercicios"][1]["id"]  # preenchido sozinho
    assert [(x["carga_kg"], x["repeticoes"]) for x in leg["series"]] == [(200.0, 9), (200.0, 8)]
    assert api("GET", f"/sessoes/{s['id']}")["json"] == s


def test_exercicio_fora_do_plano_e_aceito(api, ids):
    a1 = criar_a1(api, ids)
    body = {"treino_id": a1["id"], "data": "2026-11-27", "exercicios": [
        {"exercicio_id": ids["ex"]["Supino reto"], "ordem": 1,
         "series": [{"numero": 1, "carga_kg": 60, "repeticoes": 10}]}]}
    r = api("POST", "/sessoes", body)
    assert r["statusCode"] == 201 and r["json"]["exercicios"][0]["treino_exercicio_id"] is None


def test_progressao(api, ids):
    a1 = criar_a1(api, ids)
    api("POST", "/sessoes", sessao(a1, ids, "2026-11-27", 200))
    api("POST", "/sessoes", sessao(a1, ids, "2026-12-04", 210, extras=False))
    r = api("GET", f"/treinos/{a1['id']}/progressao", query={"exercicioId": str(ids["ex"]["Leg press"])})
    assert [(p["data"], p["carga_max"], p["volume"]) for p in r["json"]] == [
        ("2026-11-27", 200.0, 3400.0), ("2026-12-04", 210.0, 3570.0)]
    r = api("GET", f"/treinos/{a1['id']}/progressao", query={"de": "2026-12-01"})
    assert len(r["json"]) == 1
    assert api("GET", f"/treinos/{a1['id']}/progressao", query={"de": "2026-12-05", "ate": "2026-12-01"})["statusCode"] == 400


def test_listar_e_excluir_sessoes(api, ids):
    a1 = criar_a1(api, ids)
    s1 = api("POST", "/sessoes", sessao(a1, ids, "2026-11-27", 200))["json"]
    s2 = api("POST", "/sessoes", sessao(a1, ids, "2026-12-04", 210))["json"]
    r = api("GET", "/sessoes", query={"treinoId": str(a1["id"])})
    assert [s["id"] for s in r["json"]] == [s2["id"], s1["id"]]
    assert api("GET", "/sessoes", user=8)["json"] == []
    assert api("DELETE", f"/sessoes/{s1['id']}", user=8)["statusCode"] == 404
    assert api("DELETE", f"/sessoes/{s1['id']}")["statusCode"] == 204
    assert api("GET", f"/sessoes/{s1['id']}")["statusCode"] == 404


def test_nao_exclui_treino_com_sessoes(api, ids):
    a1 = criar_a1(api, ids)
    api("POST", "/sessoes", sessao(a1, ids, "2026-11-27", 200))
    r = api("DELETE", f"/treinos/{a1['id']}")
    assert r["statusCode"] == 409 and r["json"]["codigo"] == "TREINO_COM_SESSOES"


def test_remover_do_plano_mantem_historico(api, ids):
    a1 = criar_a1(api, ids)
    s = api("POST", "/sessoes", sessao(a1, ids, "2026-11-27", 200))["json"]
    api("PUT", f"/treinos/{a1['id']}/exercicios", [])
    leg = api("GET", f"/sessoes/{s['id']}")["json"]["exercicios"][0]
    assert leg["treino_exercicio_id"] is None and len(leg["series"]) == 2


def test_validacoes_sessao(api, ids):
    a1 = criar_a1(api, ids)
    outro = api("POST", "/treinos", {"nome": "X"}, user=8)["json"]
    assert api("POST", "/sessoes", sessao(outro, ids, "2026-11-27", 200))["statusCode"] == 404
    body = sessao(a1, ids, "27/11/2026", 200)
    assert api("POST", "/sessoes", body)["statusCode"] == 400
    body = sessao(a1, ids, "2026-11-27", -5)
    assert api("POST", "/sessoes", body)["statusCode"] == 400
    body = sessao(a1, ids, "2026-11-27", 200)
    body["exercicios"][0]["series"][1]["numero"] = 1
    assert api("POST", "/sessoes", body)["statusCode"] == 400
    body = sessao(a1, ids, "2026-11-27", 200)
    body["exercicios"][0]["treino_exercicio_id"] = 99999
    assert api("POST", "/sessoes", body)["statusCode"] == 400
    body = sessao(a1, ids, "2026-11-27", 200)
    body["exercicios"][0]["series"][0]["repeticoes"] = True
    assert api("POST", "/sessoes", body)["statusCode"] == 400
    # nada foi gravado pelas tentativas inválidas
    assert api("GET", "/sessoes")["json"] == []
