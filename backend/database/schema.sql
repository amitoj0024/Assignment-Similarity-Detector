-- SQLite schema for Assignment Similarity Detector
-- Enforces primary keys, foreign keys, and cascading deletes.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'teacher' CHECK (role IN ('teacher', 'admin', 'student'))
);

CREATE TABLE IF NOT EXISTS assignments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    filename TEXT NOT NULL,
    stored_filename TEXT,
    extracted_text TEXT NOT NULL,
    uploaded_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS analysis_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    assignment_a INTEGER NOT NULL,
    assignment_b INTEGER NOT NULL,
    similarity_score REAL NOT NULL CHECK (similarity_score >= 0.0 AND similarity_score <= 1.0),
    tfidf_score REAL NOT NULL DEFAULT 0.0,
    ngram_score REAL NOT NULL DEFAULT 0.0,
    similarity_category TEXT NOT NULL DEFAULT 'Low',
    created_at TEXT NOT NULL,
    CHECK (assignment_a <> assignment_b),
    FOREIGN KEY (assignment_a) REFERENCES assignments (id) ON DELETE CASCADE,
    FOREIGN KEY (assignment_b) REFERENCES assignments (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS matched_passages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    result_id INTEGER NOT NULL,
    passage_a TEXT NOT NULL,
    passage_b TEXT NOT NULL,
    similarity_score REAL NOT NULL CHECK (similarity_score >= 0.0 AND similarity_score <= 1.0),
    FOREIGN KEY (result_id) REFERENCES analysis_results (id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_assignments_user_id ON assignments (user_id);
CREATE INDEX IF NOT EXISTS idx_analysis_results_score ON analysis_results (similarity_score DESC);
CREATE INDEX IF NOT EXISTS idx_matched_passages_result_id ON matched_passages (result_id);
