-- Catálogo inicial para a demo. Alimentos: valores por 100 g (Tabela TACO).
INSERT INTO exercicio (nome) VALUES
    ('Leg press'),
    ('Cadeira extensora'),
    ('Agachamento livre'),
    ('Cadeira flexora'),
    ('Supino reto'),
    ('Supino inclinado com halteres'),
    ('Tríceps corda'),
    ('Puxada frontal'),
    ('Remada baixa'),
    ('Rosca direta'),
    ('Desenvolvimento com halteres'),
    ('Elevação lateral')
ON CONFLICT DO NOTHING;

INSERT INTO alimento (nome, kcal_100g, proteina_g, carbo_g, gordura_g) VALUES
    ('Arroz branco cozido', 128, 2.5, 28.1, 0.2),
    ('Frango grelhado',     159, 32.0, 0.0, 2.5),
    ('Ovo cozido',          146, 13.3, 0.6, 9.5),
    ('Banana prata',         98, 1.3, 26.0, 0.1)
ON CONFLICT DO NOTHING;
