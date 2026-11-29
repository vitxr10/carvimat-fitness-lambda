from conftest import token


def test_sem_token_401(api):
    r = api("GET", "/treinos", user=None)
    assert r["statusCode"] == 401
    assert r["json"]["codigo"] == "NAO_AUTORIZADO"


def test_token_expirado_e_assinatura_errada(api):
    r = api("GET", "/treinos", user=None, headers={"Authorization": f"Bearer {token(exp_offset=-10)}"})
    assert r["statusCode"] == 401 and r["json"]["mensagem"] == "token expirado"
    r = api("GET", "/treinos", user=None, headers={"authorization": f"Bearer {token(secret='x' * 40)}"})
    assert r["statusCode"] == 401


def test_rota_inexistente_e_metodo(api):
    assert api("GET", "/nada")["statusCode"] == 404
    r = api("PATCH", "/treinos")
    assert r["statusCode"] == 405 and r["json"]["codigo"] == "METODO_NAO_PERMITIDO"


def test_options_cors_sem_auth(api):
    r = api("OPTIONS", "/treinos", user=None)
    assert r["statusCode"] == 204
    assert r["headers"]["Access-Control-Allow-Origin"] == "*"


def test_barra_final_e_prefixo_de_stage(api):
    assert api("GET", "/exercicios/")["statusCode"] == 200
    assert api("GET", "/v1/exercicios")["statusCode"] == 200


def test_json_invalido(api):
    r = api("POST", "/treinos", body="{nao json")
    assert r["statusCode"] == 400 and r["json"]["codigo"] == "VALIDACAO"


def test_migrations_idempotentes(lambda_mod):
    from fitness import db
    assert db.migrate(db.get_conn()) == []


def test_reconecta_se_conexao_cair(api):
    from fitness import db
    db.get_conn().close()
    assert api("GET", "/exercicios")["statusCode"] == 200
