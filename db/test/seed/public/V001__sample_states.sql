-- Isolated test database only. Two fictional targets.
INSERT INTO public_checks (name, state) VALUES
    ('test.example.invalid', '{"failed":true}'),
    ('second-test.example.invalid', '{"failed":false}')
ON CONFLICT(name) DO NOTHING;
