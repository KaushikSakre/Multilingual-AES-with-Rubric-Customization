CREATE TABLE IF NOT EXISTS users (
    id         INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    username   TEXT NOT NULL UNIQUE,
    password   TEXT NOT NULL,
    role       TEXT NOT NULL CHECK (role IN ('user', 'admin')),
    created_at TIMESTAMP NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS rubrics (
    id               INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    topic            TEXT NOT NULL,
    difficulty_level TEXT NOT NULL,
    standard         TEXT NOT NULL,
    language         TEXT NOT NULL,
    structure        TEXT NOT NULL,
    created_by       INTEGER NOT NULL REFERENCES users (id),
    created_at       TIMESTAMP NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS submissions (
    id           INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id      INTEGER NOT NULL REFERENCES users (id),
    rubric_id    INTEGER NOT NULL REFERENCES rubrics (id),
    content      TEXT NOT NULL,
    submitted_at TIMESTAMP NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS feedback (
    id               INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    submission_id    INTEGER NOT NULL REFERENCES submissions (id),
    content_score    NUMERIC,
    grammar_score    NUMERIC,
    structure_score  NUMERIC,
    conclusion_score NUMERIC,
    final_score      NUMERIC,
    feedback_text    TEXT
);

-- Used by limits.py
CREATE TABLE IF NOT EXISTS attempts (
    id         BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    key        TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS attempts_key_time ON attempts (key, created_at);
CREATE INDEX IF NOT EXISTS attempts_time ON attempts (created_at);
