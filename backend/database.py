"""
Database management module for AI Job Hunter & Cover Letter Generator.
CS50x Final Project
"""

import os
import secrets
import sqlite3
from flask import g

DATABASE_FILENAME = os.getenv("DATABASE_PATH", "jobhunter.db")
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE_PATH = os.path.join(BASE_DIR, DATABASE_FILENAME)
SCHEMA_PATH = os.path.join(BASE_DIR, "schema.sql")
_MIGRATED_PATHS = set()


def ensure_schema_migrations(conn=None):
    """
    Safely applies additive schema migrations to existing SQLite databases
    without dropping or modifying user data.
    """
    if DATABASE_PATH in _MIGRATED_PATHS:
        return

    owns_conn = conn is None
    if owns_conn:
        conn = sqlite3.connect(DATABASE_PATH)

    try:
        # 1. Resumes additive columns
        cur = conn.execute("PRAGMA table_info(resumes)")
        resume_cols = {row[1] for row in cur.fetchall()}
        cur.close()
        if resume_cols and "manual_profile" not in resume_cols:
            conn.execute("ALTER TABLE resumes ADD COLUMN manual_profile TEXT DEFAULT '{}'")

        # 2. Users multi-user auth + BYOK additive columns
        cur = conn.execute("PRAGMA table_info(users)")
        user_cols = {row[1] for row in cur.fetchall()}
        cur.close()
        if user_cols:
            if "name" not in user_cols:
                conn.execute("ALTER TABLE users ADD COLUMN name TEXT")
            if "password_hash" not in user_cols:
                conn.execute("ALTER TABLE users ADD COLUMN password_hash TEXT")
            if "encrypted_gemini_key" not in user_cols:
                conn.execute("ALTER TABLE users ADD COLUMN encrypted_gemini_key TEXT")
            if "api_token" not in user_cols:
                conn.execute("ALTER TABLE users ADD COLUMN api_token TEXT")

            # Backfill name and unique extension API tokens for pre-existing local rows
            conn.execute("UPDATE users SET name = full_name WHERE name IS NULL OR TRIM(name) = ''")
            cur = conn.execute("SELECT id FROM users WHERE api_token IS NULL OR TRIM(api_token) = ''")
            missing_tokens = [row[0] for row in cur.fetchall()]
            cur.close()
            for uid in missing_tokens:
                conn.execute(
                    "UPDATE users SET api_token = ? WHERE id = ?",
                    (f"hw_{secrets.token_urlsafe(28)}", uid),
                )
            conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_api_token ON users(api_token)")

        conn.commit()
        _MIGRATED_PATHS.add(DATABASE_PATH)
    finally:
        if owns_conn:
            conn.close()


def get_db():
    """
    Opens a new database connection if there is none yet for the
    current application context. Configures row_factory for dict-like access.
    """
    if "db" not in g:
        g.db = sqlite3.connect(
            DATABASE_PATH,
            detect_types=sqlite3.PARSE_DECLTYPES
        )
        g.db.row_factory = sqlite3.Row
        # Enable foreign key enforcement in SQLite
        g.db.execute("PRAGMA foreign_keys = ON;")
    return g.db


def close_db(e=None):
    """Closes the database again at the end of the request."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    """Initializes the database schema and loads default seed data."""
    conn = sqlite3.connect(DATABASE_PATH)
    conn.execute("PRAGMA foreign_keys = ON;")
    with open(SCHEMA_PATH, mode="r", encoding="utf-8") as f:
        conn.executescript(f.read())
    conn.commit()
    _MIGRATED_PATHS.discard(DATABASE_PATH)
    ensure_schema_migrations(conn)
    conn.close()
    print(f"[OK] Database successfully initialized at: {DATABASE_PATH}")


def query_db(query, args=(), one=False):
    """
    Executes a SELECT query and returns a list of dictionaries,
    or a single dictionary if one=True.
    """
    cur = get_db().execute(query, args)
    rows = cur.fetchall()
    cur.close()
    result = [dict(row) for row in rows]
    return (result[0] if result else None) if one else result


def execute_db(query, args=()):
    """
    Executes an INSERT, UPDATE, or DELETE query and commits changes.
    Returns the lastrowid.
    """
    db = get_db()
    cur = db.execute(query, args)
    db.commit()
    last_id = cur.lastrowid
    cur.close()
    return last_id


if __name__ == "__main__":
    init_db()
