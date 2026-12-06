import json
import sqlite3
from pathlib import Path

DB_PATH = Path("siftcv.db")


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


def init_db() -> None:
    """Creates tables and safely migrates Module 2 columns onto an existing DB."""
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
                ai_summary TEXT,
                is_indexed INTEGER NOT NULL DEFAULT 0,
                needs_clarification INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(source, title)
            ) STRICT;
            """
        )

        # Safe column migration if profile_items already existed from Module 1
        existing_cols = {
            row["name"] for row in conn.execute("PRAGMA table_info(profile_items);").fetchall()
        }
        if "ai_summary" not in existing_cols:
            conn.execute("ALTER TABLE profile_items ADD COLUMN ai_summary TEXT;")
        if "is_indexed" not in existing_cols:
            conn.execute("ALTER TABLE profile_items ADD COLUMN is_indexed INTEGER NOT NULL DEFAULT 0;")
        if "needs_clarification" not in existing_cols:
            conn.execute(
                "ALTER TABLE profile_items ADD COLUMN needs_clarification INTEGER NOT NULL DEFAULT 0;"
            )

        # Tracks daily AI profile syncs (for the 1-2 updates/day limit)
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sync_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sync_date TEXT NOT NULL,
                items_processed INTEGER NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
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
    """Inserts or updates a profile item and resets is_indexed = 0 (dirty flag)."""
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO profile_items (source, title, raw_content, metadata_json, fetch_method, is_indexed)
            VALUES (?, ?, ?, ?, ?, 0)
            ON CONFLICT(source, title) DO UPDATE SET
                raw_content = excluded.raw_content,
                metadata_json = excluded.metadata_json,
                fetch_method = excluded.fetch_method,
                is_indexed = 0,
                updated_at = CURRENT_TIMESTAMP;
            """,
            (source, title, raw_content, json.dumps(metadata), fetch_method),
        )


def get_dirty_items() -> list[dict]:
    """Returns only rows where is_indexed == 0."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM profile_items WHERE is_indexed = 0 ORDER BY source, id;"
        ).fetchall()
    return _hydrate_rows(rows)


def get_all_items() -> list[dict]:
    """Returns all stored profile items."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM profile_items ORDER BY source, id;"
        ).fetchall()
    return _hydrate_rows(rows)


def mark_item_indexed(item_id: int, ai_summary: str, needs_clarification: bool) -> None:
    """Saves the dense engineering dossier and flips is_indexed = 1."""
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE profile_items
            SET ai_summary = ?,
                is_indexed = 1,
                needs_clarification = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?;
            """,
            (ai_summary, int(needs_clarification), item_id),
        )


def get_today_sync_count(today_iso: str) -> int:
    """Returns how many AI profile syncs ran today (YYYY-MM-DD)."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM sync_logs WHERE sync_date = ?;",
            (today_iso,),
        ).fetchone()
    return row["cnt"] if row else 0


def log_profile_sync(today_iso: str, items_processed: int) -> None:
    """Logs a completed AI sync for daily rate limiting."""
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO sync_logs (sync_date, items_processed) VALUES (?, ?);",
            (today_iso, items_processed),
        )


def build_master_dossier() -> str:
    """
    Assembles the full student Master Dossier using plain Python formatting (zero LLM calls).
    Uses ai_summary when indexed, falling back to raw_content if an item hasn't been synced yet.
    """
    items = get_all_items()
    grouped: dict[str, list[str]] = {}

    for item in items:
        content = (item.get("ai_summary") or item.get("raw_content") or "").strip()
        if not content:
            continue
        entry = f"### {item['title']}\n{content}"
        grouped.setdefault(item["source"], []).append(entry)

    sections = []
    for source, entries in grouped.items():
        sections.append(f"## {source.upper()}\n\n" + "\n\n".join(entries))

    return "\n\n---\n\n".join(sections)


def _hydrate_rows(rows: list[sqlite3.Row]) -> list[dict]:
    results = []
    for row in rows:
        item = dict(row)
        item["metadata"] = json.loads(item.pop("metadata_json"))
        results.append(item)
    return results
def save_clarification_answer(title: str, question: str, answer: str) -> bool:
    """
    Appends a verified user clarification directly onto the matching profile item's
    ai_summary and clears needs_clarification so future JDs benefit automatically.
    """
    cleaned_answer = answer.strip()
    if not cleaned_answer:
        return False

    with get_connection() as conn:
        row = conn.execute(
            "SELECT id, ai_summary, raw_content FROM profile_items WHERE title = ? LIMIT 1;",
            (title,),
        ).fetchone()
        if not row:
            return False

        base_text = (row["ai_summary"] or row["raw_content"] or "").strip()
        updated_summary = (
            f"{base_text}\n"
            f"Verified User Clarification — Q: {question.strip()} | A: {cleaned_answer}"
        ).strip()

        conn.execute(
            """
            UPDATE profile_items
            SET ai_summary = ?,
                needs_clarification = 0,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?;
            """,
            (updated_summary, row["id"]),
        )
    return True