-- Optional, bind :name. Never replace an existing alert history.
INSERT INTO public_checks (name, state)
SELECT :name, '{}'
WHERE typeof(:name) = 'text' AND length(trim(:name)) > 0
ON CONFLICT(name) DO NOTHING;
