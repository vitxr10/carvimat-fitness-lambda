def almoco(ids, data_hora="2026-11-27T12:30:00-03:00"):
    return {"data_hora": data_hora, "tipo": "almoco", "itens": [
        {"alimento_id": ids["al"]["Arroz branco cozido"], "quantidade_g": 150},
        {"alimento_id": ids["al"]["Frango grelhado"], "quantidade_g": 120},
    ]}


def test_registrar_refeicao_calcula_macros(api, ids):
    r = api("POST", "/refeicoes", almoco(ids))
    assert r["statusCode"] == 201, r
    ref = r["json"]
    assert ref["data_hora"] == "2026-11-27T12:30:00-03:00"
    assert [i["macros"]["kcal"] for i in ref["itens"]] == [192.0, 190.8]
    assert ref["totais"] == {"kcal": 382.8, "proteina_g": 42.2, "carbo_g": 42.2, "gordura_g": 3.3}
    assert api("GET", f"/refeicoes/{ref['id']}")["json"] == ref
    assert api("GET", f"/refeicoes/{ref['id']}", user=8)["statusCode"] == 404


def test_dia_no_horario_de_brasilia(api, ids):
    api("POST", "/refeicoes", almoco(ids, "2026-11-27T23:30:00-03:00"))  # 02:30 UTC do dia 28
    api("POST", "/refeicoes", almoco(ids, "2026-11-28T00:10:00"))          # sem fuso = Brasília
    dia27 = api("GET", "/refeicoes", query={"data": "2026-11-27"})["json"]
    dia28 = api("GET", "/refeicoes", query={"data": "2026-11-28"})["json"]
    assert [r["data_hora"] for r in dia27] == ["2026-11-27T23:30:00-03:00"]
    assert [r["data_hora"] for r in dia28] == ["2026-11-28T00:10:00-03:00"]


def test_resumo_diario(api, ids):
    api("POST", "/refeicoes", almoco(ids))
    api("POST", "/refeicoes", {"data_hora": "2026-11-27T07:30:00-03:00", "tipo": "cafe_da_manha", "itens": [
        {"alimento_id": ids["al"]["Ovo cozido"], "quantidade_g": 100},
        {"alimento_id": ids["al"]["Banana prata"], "quantidade_g": 90}]})
    r = api("GET", "/resumo-diario", query={"data": "2026-11-27"})["json"]
    assert r["data"] == "2026-11-27" and r["total_refeicoes"] == 2
    assert r["totais"]["kcal"] == 617.0  # 382.8 + 146 + 88.2
    vazio = api("GET", "/resumo-diario", query={"data": "2026-11-01"})["json"]
    assert vazio["total_refeicoes"] == 0 and vazio["totais"]["kcal"] == 0
    assert api("GET", "/resumo-diario")["statusCode"] == 400


def test_listar_refeicoes_sem_data_usa_hoje(api, ids):
    assert api("GET", "/refeicoes")["statusCode"] == 200


def test_excluir_refeicao(api, ids):
    ref = api("POST", "/refeicoes", almoco(ids))["json"]
    assert api("DELETE", f"/refeicoes/{ref['id']}", user=8)["statusCode"] == 404
    assert api("DELETE", f"/refeicoes/{ref['id']}")["statusCode"] == 204
    assert api("GET", "/refeicoes", query={"data": "2026-11-27"})["json"] == []


def test_validacoes_refeicao(api, ids):
    b = almoco(ids); b["tipo"] = "brunch"
    assert api("POST", "/refeicoes", b)["statusCode"] == 400
    b = almoco(ids); b["itens"][0]["quantidade_g"] = 0
    assert api("POST", "/refeicoes", b)["statusCode"] == 400
    b = almoco(ids); b["itens"][0]["alimento_id"] = 99999
    r = api("POST", "/refeicoes", b)
    assert r["statusCode"] == 404 and r["json"]["codigo"] == "ALIMENTO_NAO_ENCONTRADO"
    b = almoco(ids); b["itens"] = []
    assert api("POST", "/refeicoes", b)["statusCode"] == 400


def test_alimentos(api):
    r = api("POST", "/alimentos", {"nome": "Feijão carioca cozido", "kcal_100g": 76,
                                   "proteina_g": 4.8, "carbo_g": 13.6, "gordura_g": 0.5})
    assert r["statusCode"] == 201 and r["json"]["kcal_100g"] == 76.0
    assert api("POST", "/alimentos", {"nome": "feijão carioca cozido", "kcal_100g": 1,
                                      "proteina_g": 0, "carbo_g": 0, "gordura_g": 0})["statusCode"] == 409
    assert [a["nome"] for a in api("GET", "/alimentos", query={"nome": "feij"})["json"]] == ["Feijão carioca cozido"]
    assert api("POST", "/alimentos", {"nome": "X", "kcal_100g": 10})["statusCode"] == 400
