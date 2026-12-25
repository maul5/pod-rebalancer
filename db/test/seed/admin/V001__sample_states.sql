-- Isolated test database only. Two fictional targets.
INSERT INTO checks (env, state) VALUES
    ('test-admin', '{"failed":true}'),
    ('second-test-admin', '{"failed":false}')
ON CONFLICT(env) DO NOTHING;
