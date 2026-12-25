-- SQLite baseline: one last alert state per env.
CREATE TABLE IF NOT EXISTS checks (
    env TEXT PRIMARY KEY,
    state TEXT
);
