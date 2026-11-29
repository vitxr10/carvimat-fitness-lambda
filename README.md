# carvimat-fitness-lambda

Lambda **Fitness** do app agêntico de musculação (Hack Brasil 2026). Implementa as 21 rotas
de treino e dieta do contrato `openapi-fitness.yaml` sobre PostgreSQL (Supabase/Neon).

## Estrutura

```
app/
  app.py                    # Handler: app.lambda_handler
  fitness/
    main.py                 # roteamento, 1 requisição = 1 transação
    auth.py                 # user_id do JWT (nunca do body/URL)
    db.py                   # conexão reaproveitada + migrations no cold start
    validation.py           # validação -> 400 {codigo, mensagem}
    handlers/               # catalogo, treino, sessao, dieta
    migrations/             # 001_schema.sql, 002_seed_catalogo.sql
tests/                      # integração contra Postgres real
scripts/token_dev.py        # gera JWT de desenvolvimento
template.yaml               # SAM
```

## Decisões

- **Autenticação:** `Authorization: Bearer <JWT HS256>` emitido pela **Lambda User**
  (usuário + senha). As duas Lambdas usam o mesmo `JWT_SECRET`. O `user_id` vai na claim
  `sub` **como string** (ex. `"7"`) e o token precisa de `exp`. Se um authorizer for colocado
  no API Gateway depois, `requestContext.authorizer` é usado automaticamente.
- **Recurso de outro usuário responde 404**, nunca 403.
- **Catálogos globais:** `exercicio` e `alimento` não têm dono; nome único sem diferenciar
  maiúsculas (409 se repetir).
- **Dia = horário de Brasília.** `/refeicoes?data=` e `/resumo-diario?data=` consideram
  00:00–24:00 em `America/Sao_Paulo`. `data_hora` sem fuso é tratado como Brasília; respostas
  saem em `-03:00`.
- **Calorias e macros são calculados**, nunca gravados (1 casa decimal).
- **`POST /sessoes` e `POST /refeicoes`** gravam o agregado inteiro numa transação.
  Em `POST /sessoes`, se `treino_exercicio_id` vier nulo e o exercício estiver no plano do
  treino, o vínculo plano × feito é preenchido sozinho (o agente não precisa saber esse id).
- **`PUT /treinos/{id}/exercicios`** mantém o id dos exercícios que continuam no plano;
  removidos viram `treino_exercicio_id = null` nas sessões antigas (histórico preservado).
- **Além do contrato:** `409 TREINO_JA_EXISTE` (nome de treino repetido para o mesmo usuário)
  e `409 TREINO_COM_SESSOES` (não exclui ficha com histórico). Atualizar o OpenAPI.
- **Logs** registram método, rota, status, user_id e tempo. Nunca o body (LGPD).
- `register_burned_calories` fica fora do MVP.

## Banco

Use a URL do **pooler** (Supabase: porta 6543; Neon: host `-pooler`). A conexão já vem com
`prepare_threshold=None`, compatível com pooler em modo transaction. Com `AUTO_MIGRATE=true`,
as migrations pendentes em `app/fitness/migrations/` rodam no cold start (com advisory lock)
e ficam registradas em `fitness_schema_migrations`. Nova mudança de schema = novo arquivo
`003_...sql`; nunca edite um já aplicado.

## Rodar os testes

```bash
pip install -r tests/requirements.txt
python -m pytest tests -v
```

No Linux/macOS o `pgserver` sobe um Postgres embutido. No Windows (ou para usar outro banco),
defina `TEST_DATABASE_URL=postgresql://user:senha@localhost:5432/postgres`; os testes criam e
apagam um banco temporário.

## Rodar local com SAM

```bash
sam build
sam local start-api --parameter-overrides "DatabaseUrl=<url>" "JwtSecret=<segredo>"
TOKEN=$(JWT_SECRET=<segredo> python scripts/token_dev.py 7)
curl -H "Authorization: Bearer $TOKEN" "http://127.0.0.1:3000/exercicios?nome=leg"
```

## Deploy

O workflow `.github/workflows/main.yml` roda os testes (Postgres em service container) e, em
push na `main`, faz `sam deploy`. Secrets do repositório: `AWS_ACCESS_KEY_ID`,
`AWS_SECRET_ACCESS_KEY`, `AWS_REGION` (ex. `sa-east-1`), `DATABASE_URL`, `JWT_SECRET`
(mínimo 32 caracteres, o mesmo da Lambda User).

Manual: `sam build && sam deploy --guided` (informe `DatabaseUrl` e `JwtSecret`).

### API Gateway único

O template cria uma API própria (`FitnessApiUrl`) para testar a Fitness isolada. Para o
gateway único, importe o `openapi-fitness.yaml` com a integração `aws_proxy` apontando para o
output `FitnessFunctionArn` e dê permissão de invocação:

```bash
aws lambda add-permission --function-name <FitnessFunctionArn> \
  --statement-id apigw-unico --action lambda:InvokeFunction \
  --principal apigateway.amazonaws.com \
  --source-arn "arn:aws:execute-api:<regiao>:<conta>:<apiId>/*"
```
