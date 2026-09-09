"""
Database management module for AI Job Hunter & Cover Letter Generator.
CS50x Final Project
"""

import os
import sqlite3
from flask import g

DATABASE_FILENAME = os.getenv("DATABASE_PATH", "jobhunter.db")
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE_PATH = os.path.join(BASE_DIR, DATABASE_FILENAME)
SCHEMA_PATH = os.path.join(BASE_DIR, "schema.sql")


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
