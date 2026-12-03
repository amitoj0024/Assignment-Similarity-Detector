"""SQLite database connection management and parameterized CRUD helpers.

Security notes:
- Always enables `PRAGMA foreign_keys = ON`.
- Uses parameterized SQL queries (`?` placeholders) exclusively to prevent SQL injection.
- Hashes passwords with Werkzeug's PBKDF2/scrypt password hashing; never stores plaintext passwords.
"""

from __future__ import annotations

import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Optional

from werkzeug.security import check_password_hash, generate_password_hash

from config import Config

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def get_connection(db_path: str | Path = Config.DATABASE_PATH) -> sqlite3.Connection:
    """Open a SQLite connection with row dictionary access and foreign keys enabled."""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(db_path: str | Path = Config.DATABASE_PATH) -> None:
    """Create all required tables from schema.sql if they do not exist."""
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    with get_connection(db_path) as conn:
        conn.executescript(schema_sql)
        # Ensure at least one default teacher record exists for assignment ownership.
        existing = conn.execute(
            "SELECT id FROM users WHERE email = ?",
            ("teacher@local.edu",),
        ).fetchone()
        if existing is None:
            # Generate a random initial password hash (never plaintext).
            random_seed_pw = secrets.token_urlsafe(24)
            conn.execute(
                """
                INSERT INTO users (name, email, password_hash, role)
                VALUES (?, ?, ?, ?)
                """,
                (
                    "Default Teacher",
                    "teacher@local.edu",
                    generate_password_hash(random_seed_pw),
                    "teacher",
                ),
            )
        conn.commit()


# ---------------------------------------------------------------------------
# User Operations (Secure Password Hashing & Role Verification)
# ---------------------------------------------------------------------------


def create_user(
    name: str,
    email: str,
    password: str,
    role: str = "teacher",
    db_path: str | Path = Config.DATABASE_PATH,
) -> dict[str, Any]:
    """Create a user with a securely hashed password."""
    if role not in ("teacher", "admin", "student"):
        raise ValueError("Invalid role. Must be 'teacher', 'admin', or 'student'.")

    pw_hash = generate_password_hash(password)
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO users (name, email, password_hash, role)
            VALUES (?, ?, ?, ?)
            """,
            (name.strip(), email.strip().lower(), pw_hash, role),
        )
        conn.commit()
        user_id = cursor.lastrowid

    return {
        "id": user_id,
        "name": name.strip(),
        "email": email.strip().lower(),
        "role": role,
    }


def get_user_by_id(
    user_id: int,
    db_path: str | Path = Config.DATABASE_PATH,
) -> Optional[dict[str, Any]]:
    """Fetch a user record (excluding password_hash) by ID."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT id, name, email, role FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
    return dict(row) if row else None


def verify_user_credentials(
    email: str,
    password: str,
    db_path: str | Path = Config.DATABASE_PATH,
) -> Optional[dict[str, Any]]:
    """Verify user email and password against the stored password hash."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT id, name, email, password_hash, role FROM users WHERE email = ?",
            (email.strip().lower(),),
        ).fetchone()
    if row is None:
        return None
    if not check_password_hash(row["password_hash"], password):
        return None
    return {
        "id": row["id"],
        "name": row["name"],
        "email": row["email"],
        "role": row["role"],
    }


def get_default_teacher_id(db_path: str | Path = Config.DATABASE_PATH) -> Optional[int]:
    """Return the default teacher user ID for local classroom sessions."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT id FROM users WHERE role = 'teacher' ORDER BY id ASC LIMIT 1"
        ).fetchone()
    return int(row["id"]) if row else None


# ---------------------------------------------------------------------------
# Assignment Operations
# ---------------------------------------------------------------------------


def insert_assignment(
    filename: str,
    extracted_text: str,
    user_id: Optional[int] = None,
    stored_filename: Optional[str] = None,
    uploaded_at: Optional[str] = None,
    db_path: str | Path = Config.DATABASE_PATH,
) -> dict[str, Any]:
    """Insert an uploaded assignment record and return its stored representation."""
    timestamp = uploaded_at or datetime.now(timezone.utc).isoformat()
    owner_id = user_id if user_id is not None else get_default_teacher_id(db_path)

    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO assignments (user_id, filename, stored_filename, extracted_text, uploaded_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (owner_id, filename, stored_filename, extracted_text, timestamp),
        )
        conn.commit()
        assignment_id = cursor.lastrowid

    return {
        "id": assignment_id,
        "user_id": owner_id,
        "filename": filename,
        "stored_filename": stored_filename,
        "extracted_text": extracted_text,
        "uploaded_at": timestamp,
    }


def get_assignment_by_id(
    assignment_id: int,
    db_path: str | Path = Config.DATABASE_PATH,
) -> Optional[dict[str, Any]]:
    """Fetch a single assignment by primary key."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT id, user_id, filename, stored_filename, extracted_text, uploaded_at
            FROM assignments
            WHERE id = ?
            """,
            (assignment_id,),
        ).fetchone()
    return dict(row) if row else None


def get_assignments_by_ids(
    assignment_ids: Iterable[int],
    db_path: str | Path = Config.DATABASE_PATH,
) -> list[dict[str, Any]]:
    """Fetch assignments matching a collection of integer IDs."""
    ids = [int(aid) for aid in assignment_ids]
    if not ids:
        return []

    placeholders = ", ".join("?" for _ in ids)
    query = f"""
        SELECT id, user_id, filename, stored_filename, extracted_text, uploaded_at
        FROM assignments
        WHERE id IN ({placeholders})
        ORDER BY id ASC
    """
    with get_connection(db_path) as conn:
        rows = conn.execute(query, ids).fetchall()
    return [dict(r) for r in rows]


def list_assignments(db_path: str | Path = Config.DATABASE_PATH) -> list[dict[str, Any]]:
    """Return all uploaded assignments ordered by upload ID ascending."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, user_id, filename, stored_filename, extracted_text, uploaded_at
            FROM assignments
            ORDER BY id ASC
            """
        ).fetchall()
    return [dict(r) for r in rows]


def clear_all_assignments_and_results(
    db_path: str | Path = Config.DATABASE_PATH,
) -> dict[str, int]:
    """Delete all uploaded assignments, analysis results, and matched passages.

    Preserves user accounts in the `users` table.
    """
    with get_connection(db_path) as conn:
        passages_deleted = conn.execute("DELETE FROM matched_passages").rowcount
        results_deleted = conn.execute("DELETE FROM analysis_results").rowcount
        assignments_deleted = conn.execute("DELETE FROM assignments").rowcount
        conn.commit()

    return {
        "assignments_deleted": assignments_deleted,
        "results_deleted": results_deleted,
        "passages_deleted": passages_deleted,
    }


# ---------------------------------------------------------------------------
# Analysis Results & Matched Passages Operations
# ---------------------------------------------------------------------------


def save_analysis_result(
    assignment_a_id: int,
    assignment_b_id: int,
    similarity_score: float,
    tfidf_score: float = 0.0,
    ngram_score: float = 0.0,
    similarity_category: str = "Low",
    matched_passages: Optional[list[dict[str, Any]]] = None,
    db_path: str | Path = Config.DATABASE_PATH,
) -> int:
    """Persist a pairwise analysis result and its matched passages atomically."""
    created_at = datetime.now(timezone.utc).isoformat()

    with get_connection(db_path) as conn:
        # Remove any stale previous result for the same unordered pair so results stay current.
        conn.execute(
            """
            DELETE FROM analysis_results
            WHERE (assignment_a = ? AND assignment_b = ?)
               OR (assignment_a = ? AND assignment_b = ?)
            """,
            (assignment_a_id, assignment_b_id, assignment_b_id, assignment_a_id),
        )

        cursor = conn.execute(
            """
            INSERT INTO analysis_results (
                assignment_a,
                assignment_b,
                similarity_score,
                tfidf_score,
                ngram_score,
                similarity_category,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                assignment_a_id,
                assignment_b_id,
                float(similarity_score),
                float(tfidf_score),
                float(ngram_score),
                similarity_category,
                created_at,
            ),
        )
        result_id = int(cursor.lastrowid)

        if matched_passages:
            conn.executemany(
                """
                INSERT INTO matched_passages (result_id, passage_a, passage_b, similarity_score)
                VALUES (?, ?, ?, ?)
                """,
                [
                    (
                        result_id,
                        item["passage_a"],
                        item["passage_b"],
                        float(item["similarity_score"]),
                    )
                    for item in matched_passages
                ],
            )
        conn.commit()

    return result_id


def get_matched_passages_for_result(
    result_id: int,
    db_path: str | Path = Config.DATABASE_PATH,
) -> list[dict[str, Any]]:
    """Fetch stored matched passages for a specific analysis result, highest score first."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, result_id, passage_a, passage_b, similarity_score
            FROM matched_passages
            WHERE result_id = ?
            ORDER BY similarity_score DESC, id ASC
            """,
            (result_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def list_analysis_results(
    db_path: str | Path = Config.DATABASE_PATH,
) -> list[dict[str, Any]]:
    """Fetch all analysis results joined with assignment filenames, ranked highest first."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT
                ar.id,
                ar.assignment_a AS assignment_a_id,
                ar.assignment_b AS assignment_b_id,
                a.filename AS assignment_a,
                b.filename AS assignment_b,
                ar.similarity_score,
                ar.tfidf_score,
                ar.ngram_score,
                ar.similarity_category,
                ar.created_at,
                (
                    SELECT COUNT(*)
                    FROM matched_passages mp
                    WHERE mp.result_id = ar.id
                ) AS matched_passage_count
            FROM analysis_results ar
            INNER JOIN assignments a ON a.id = ar.assignment_a
            INNER JOIN assignments b ON b.id = ar.assignment_b
            ORDER BY ar.similarity_score DESC, ar.id DESC
            """
        ).fetchall()
    return [dict(r) for r in rows]


def get_analysis_result_by_id(
    result_id: int,
    db_path: str | Path = Config.DATABASE_PATH,
) -> Optional[dict[str, Any]]:
    """Fetch a single analysis result along with both assignments' filenames and texts."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT
                ar.id,
                ar.assignment_a AS assignment_a_id,
                ar.assignment_b AS assignment_b_id,
                a.filename AS assignment_a,
                b.filename AS assignment_b,
                a.extracted_text AS assignment_a_text,
                b.extracted_text AS assignment_b_text,
                ar.similarity_score,
                ar.tfidf_score,
                ar.ngram_score,
                ar.similarity_category,
                ar.created_at
            FROM analysis_results ar
            INNER JOIN assignments a ON a.id = ar.assignment_a
            INNER JOIN assignments b ON b.id = ar.assignment_b
            WHERE ar.id = ?
            """,
            (result_id,),
        ).fetchone()
    return dict(row) if row else None
