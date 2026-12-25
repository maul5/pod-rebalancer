-- Optional, bind :env. Never replace an existing alert history.
INSERT INTO checks (env, state)
SELECT :env, '{}'
WHERE typeof(:env) = 'text' AND length(trim(:env)) > 0
ON CONFLICT(env) DO NOTHING;
