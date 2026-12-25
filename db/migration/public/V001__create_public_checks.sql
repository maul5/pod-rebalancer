-- SQLite baseline: one last alert state per name.
CREATE TABLE IF NOT EXISTS public_checks (
    name TEXT PRIMARY KEY,
    state TEXT
);
