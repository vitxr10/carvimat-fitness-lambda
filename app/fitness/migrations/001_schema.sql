-- Schema inicial da Lambda Fitness (modelo lógico do whiteboard).
-- usuario_id não tem FK: a tabela de usuários pertence à Lambda User.

-- ---------- Catálogo (global) ----------
CREATE TABLE exercicio (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nome       TEXT NOT NULL CHECK (length(btrim(nome)) > 0),
    criado_em  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX exercicio_nome_uk ON exercicio (lower(nome));

CREATE TABLE alimento (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nome        TEXT NOT NULL CHECK (length(btrim(nome)) > 0),
    kcal_100g   NUMERIC(7,2) NOT NULL CHECK (kcal_100g >= 0),
    proteina_g  NUMERIC(6,2) NOT NULL CHECK (proteina_g >= 0),
    carbo_g     NUMERIC(6,2) NOT NULL CHECK (carbo_g >= 0),
    gordura_g   NUMERIC(6,2) NOT NULL CHECK (gordura_g >= 0),
    criado_em   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX alimento_nome_uk ON alimento (lower(nome));

-- ---------- Treino: plano ----------
CREATE TABLE treino (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    usuario_id  BIGINT NOT NULL,
    nome        TEXT NOT NULL CHECK (length(btrim(nome)) > 0),
    descricao   TEXT,
    criado_em   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX treino_usuario_nome_uk ON treino (usuario_id, lower(nome));

CREATE TABLE treino_exercicio (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    treino_id     BIGINT NOT NULL REFERENCES treino (id) ON DELETE CASCADE,
    exercicio_id  BIGINT NOT NULL REFERENCES exercicio (id),
    ordem         INT NOT NULL CHECK (ordem >= 1),
    series_alvo   INT CHECK (series_alvo >= 1),
    reps_alvo     INT CHECK (reps_alvo >= 1),
    CONSTRAINT treino_exercicio_exercicio_uk UNIQUE (treino_id, exercicio_id),
    CONSTRAINT treino_exercicio_ordem_uk UNIQUE (treino_id, ordem) DEFERRABLE INITIALLY DEFERRED
);

-- ---------- Treino: execução ----------
CREATE TABLE sessao_treino (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    treino_id   BIGINT NOT NULL REFERENCES treino (id) ON DELETE RESTRICT,
    usuario_id  BIGINT NOT NULL,
    data        DATE NOT NULL,
    criado_em   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX sessao_treino_usuario_data_idx ON sessao_treino (usuario_id, data);
CREATE INDEX sessao_treino_treino_data_idx ON sessao_treino (treino_id, data);

CREATE TABLE sessao_exercicio (
    id                   BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sessao_id            BIGINT NOT NULL REFERENCES sessao_treino (id) ON DELETE CASCADE,
    exercicio_id         BIGINT NOT NULL REFERENCES exercicio (id),
    treino_exercicio_id  BIGINT REFERENCES treino_exercicio (id) ON DELETE SET NULL,
    ordem                INT NOT NULL CHECK (ordem >= 1),
    CONSTRAINT sessao_exercicio_ordem_uk UNIQUE (sessao_id, ordem)
);
CREATE INDEX sessao_exercicio_exercicio_idx ON sessao_exercicio (exercicio_id);

CREATE TABLE serie (
    id                   BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sessao_exercicio_id  BIGINT NOT NULL REFERENCES sessao_exercicio (id) ON DELETE CASCADE,
    numero               INT NOT NULL CHECK (numero >= 1),
    carga_kg             NUMERIC(6,2) NOT NULL CHECK (carga_kg >= 0),
    repeticoes           INT NOT NULL CHECK (repeticoes >= 1),
    CONSTRAINT serie_numero_uk UNIQUE (sessao_exercicio_id, numero)
);

-- ---------- Dieta ----------
CREATE TABLE refeicao (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    usuario_id  BIGINT NOT NULL,
    data_hora   TIMESTAMPTZ NOT NULL,
    tipo        TEXT NOT NULL CHECK (tipo IN
                ('cafe_da_manha','almoco','lanche','jantar','ceia','pre_treino','pos_treino')),
    criado_em   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX refeicao_usuario_data_idx ON refeicao (usuario_id, data_hora);

CREATE TABLE refeicao_alimento (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    refeicao_id   BIGINT NOT NULL REFERENCES refeicao (id) ON DELETE CASCADE,
    alimento_id   BIGINT NOT NULL REFERENCES alimento (id),
    quantidade_g  NUMERIC(7,2) NOT NULL CHECK (quantidade_g > 0)
);
CREATE INDEX refeicao_alimento_refeicao_idx ON refeicao_alimento (refeicao_id);
