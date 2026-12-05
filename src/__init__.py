import json
import sqlite3
from pathlib import Path

DB_PATH = Path("siftcv.db")


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row  # Lets us access columns by name like row["title"]
    conn.execute("PRAGMA journal_mode = WAL;")  # Better concurrent read/write safety
    return conn


def init_db() -> None:
    """Creates the profile_items table if it does not already exist."""
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS profile_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source TEXT NOT NULL,
                title TEXT NOT NULL,
                raw_content TEXT,
                metadata_json TEXT NOT NULL,
                fetch_method TEXT NOT NULL,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(source, title)
            ) STRICT;
            """
        )


def upsert_item(
    source: str,
    title: str,
    raw_content: str,
    metadata: dict,
    fetch_method: str = "api",
) -> None:
    """Inserts a new profile item or updates it if (source, title) already exists."""
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO profile_items (source, title, raw_content, metadata_json, fetch_method)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(source, title) DO UPDATE SET
                raw_content = excluded.raw_content,
                metadata_json = excluded.metadata_json,
                fetch_method = excluded.fetch_method,
                updated_at = CURRENT_TIMESTAMP;
            """,
            (source, title, raw_content, json.dumps(metadata), fetch_method),
        )


def get_all_items() -> list[dict]:
    """Fetches all stored profile items as clean Python dicts."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id, source, title, raw_content, metadata_json, fetch_method, updated_at FROM profile_items ORDER BY source, id"
        ).fetchall()

    results = []
    for row in rows:
        item = dict(row)
        item["metadata"] = json.loads(item.pop("metadata_json"))
        results.append(item)
    return results