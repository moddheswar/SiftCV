import json
import sqlite3
from pathlib import Path

DB_PATH = Path("siftcv.db")


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db() -> None:
    """Create user-scoped tables and safely migrate legacy databases."""
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                full_name TEXT NOT NULL,
                email TEXT UNIQUE,
                phone TEXT DEFAULT '',
                location TEXT DEFAULT '',
                links_json TEXT DEFAULT '[]',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        profile_columns = _table_columns(conn, "profile_items")
        if profile_columns and "normalized_json" not in profile_columns:
            conn.execute("ALTER TABLE profile_items ADD COLUMN normalized_json TEXT")
            conn.execute(
                "UPDATE profile_items SET is_indexed = 0 WHERE normalized_json IS NULL"
            )
        profile_sql_row = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='profile_items'"
        ).fetchone()
        profile_sql = profile_sql_row["sql"] if profile_sql_row else ""
        normalized_profile_sql = profile_sql.upper().replace(" ", "")
        needs_profile_rebuild = (
            not profile_columns
            or "user_id" not in profile_columns
            or "UNIQUE(USER_ID,SOURCE,TITLE)" not in normalized_profile_sql
        )

        if needs_profile_rebuild:
            legacy_rows = []
            if profile_columns:
                legacy_rows = conn.execute("SELECT * FROM profile_items").fetchall()
                conn.execute("ALTER TABLE profile_items RENAME TO profile_items_legacy")
            baseline_id = _ensure_baseline_user(conn) if any(
                "user_id" not in row.keys() or row["user_id"] is None
                for row in legacy_rows
            ) else None

            conn.execute(
                """
                CREATE TABLE profile_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    source TEXT NOT NULL,
                    title TEXT NOT NULL,
                    raw_content TEXT,
                    metadata_json TEXT NOT NULL,
                    fetch_method TEXT NOT NULL,
                    ai_summary TEXT,
                    normalized_json TEXT,
                    is_indexed INTEGER NOT NULL DEFAULT 0,
                    needs_clarification INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(user_id, source, title)
                ) STRICT
                """
            )
            for row in legacy_rows:
                legacy = dict(row)
                conn.execute(
                    """
                    INSERT OR REPLACE INTO profile_items
                        (id, user_id, source, title, raw_content, metadata_json, fetch_method,
                         ai_summary, normalized_json, is_indexed, needs_clarification, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        legacy["id"],
                        legacy.get("user_id") or baseline_id,
                        legacy["source"],
                        legacy["title"],
                        legacy.get("raw_content"),
                        legacy.get("metadata_json", "{}"),
                        legacy.get("fetch_method", "api"),
                        legacy.get("ai_summary"),
                        legacy.get("normalized_json"),
                        legacy.get("is_indexed", 0),
                        legacy.get("needs_clarification", 0),
                        legacy.get("updated_at"),
                    ),
                )
            if conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='profile_items_legacy'"
            ).fetchone():
                conn.execute("DROP TABLE profile_items_legacy")

        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_profile_items_user_dirty "
            "ON profile_items(user_id, is_indexed)"
        )
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_profile_items_user_source_title "
            "ON profile_items(user_id, source, title)"
        )

        sync_columns = _table_columns(conn, "sync_logs")
        needs_sync_rebuild = not sync_columns or "user_id" not in sync_columns
        if needs_sync_rebuild:
            legacy_sync_rows = []
            if sync_columns:
                legacy_sync_rows = conn.execute("SELECT * FROM sync_logs").fetchall()
                conn.execute("ALTER TABLE sync_logs RENAME TO sync_logs_legacy")
            baseline_id = _ensure_baseline_user(conn) if any(
                "user_id" not in row.keys() or row["user_id"] is None
                for row in legacy_sync_rows
            ) else None

            conn.execute(
                """
                CREATE TABLE sync_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    sync_date TEXT NOT NULL,
                    items_processed INTEGER NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                ) STRICT
                """
            )
            for row in legacy_sync_rows:
                legacy = dict(row)
                conn.execute(
                    """
                    INSERT INTO sync_logs (user_id, sync_date, items_processed, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        legacy.get("user_id") or baseline_id,
                        legacy["sync_date"],
                        legacy["items_processed"],
                        legacy.get("created_at"),
                    ),
                )
            if conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='sync_logs_legacy'"
            ).fetchone():
                conn.execute("DROP TABLE sync_logs_legacy")

        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_sync_logs_user_date "
            "ON sync_logs(user_id, sync_date)"
        )


def _table_columns(conn: sqlite3.Connection, table_name: str) -> set[str]:
    exists = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table_name,)
    ).fetchone()
    if not exists:
        return set()
    return {row["name"] for row in conn.execute(f"PRAGMA table_info({table_name})").fetchall()}


def _ensure_baseline_user(conn: sqlite3.Connection) -> int:
    conn.execute(
        "INSERT OR IGNORE INTO users (username, full_name) VALUES ('baseline', 'Baseline User')"
    )
    row = conn.execute("SELECT id FROM users WHERE username = 'baseline'").fetchone()
    if not row:
        raise RuntimeError("Unable to create baseline user while migrating legacy records.")
    return row["id"]


def create_or_get_user(
    username: str,
    full_name: str,
    email: str | None = None,
    phone: str = "",
    location: str = "",
    links: list[str] | None = None,
) -> int:
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO users (username, full_name, email, phone, location, links_json)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(username) DO UPDATE SET
                full_name = excluded.full_name,
                email = COALESCE(excluded.email, users.email),
                phone = excluded.phone,
                location = excluded.location,
                links_json = excluded.links_json
            """,
            (
                username.strip(),
                full_name.strip(),
                email,
                phone,
                location,
                json.dumps(links or []),
            ),
        )
        row = conn.execute(
            "SELECT id FROM users WHERE username = ?",
            (username.strip(),),
        ).fetchone()
    if not row:
        raise RuntimeError(f"Unable to create or retrieve user '{username}'")
    return row["id"]


def get_user(user_id: int) -> dict | None:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if not row:
        return None
    user = dict(row)
    user["links"] = json.loads(user.pop("links_json") or "[]")
    return user


def list_users() -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM users ORDER BY id").fetchall()
    users = []
    for row in rows:
        user = dict(row)
        user["links"] = json.loads(user.pop("links_json") or "[]")
        users.append(user)
    return users


def upsert_item(
    user_id: int,
    source: str,
    title: str,
    raw_content: str,
    metadata: dict,
    fetch_method: str = "api",
) -> None:
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO profile_items
                (user_id, source, title, raw_content, metadata_json, fetch_method, is_indexed)
            VALUES (?, ?, ?, ?, ?, ?, 0)
            ON CONFLICT(user_id, source, title) DO UPDATE SET
                raw_content = excluded.raw_content,
                metadata_json = excluded.metadata_json,
                fetch_method = excluded.fetch_method,
                normalized_json = NULL,
                is_indexed = 0,
                updated_at = CURRENT_TIMESTAMP
            """,
            (user_id, source, title, raw_content, json.dumps(metadata), fetch_method),
        )


def get_dirty_items(user_id: int) -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM profile_items
            WHERE user_id = ? AND is_indexed = 0
            ORDER BY source, id
            """,
            (user_id,),
        ).fetchall()
    return _hydrate_rows(rows)


def get_all_items(user_id: int) -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM profile_items WHERE user_id = ? ORDER BY source, id",
            (user_id,),
        ).fetchall()
    return _hydrate_rows(rows)


def mark_item_synced(
    user_id: int,
    item_id: int,
    ai_summary: str,
    needs_clarification: bool,
    normalized_json: dict | None = None,
) -> None:
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE profile_items
            SET ai_summary = ?, normalized_json = ?, is_indexed = 1, needs_clarification = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ? AND user_id = ?
            """,
            (
                ai_summary,
                json.dumps(normalized_json) if normalized_json is not None else None,
                int(needs_clarification),
                item_id,
                user_id,
            ),
        )


def mark_item_indexed(
    item_id: int,
    ai_summary: str,
    needs_clarification: bool,
    user_id: int,
    normalized_json: dict | None = None,
) -> None:
    mark_item_synced(
        user_id,
        item_id,
        ai_summary,
        needs_clarification,
        normalized_json,
    )


def get_daily_sync_count(user_id: int, sync_date: str) -> int:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM sync_logs WHERE user_id = ? AND sync_date = ?",
            (user_id, sync_date),
        ).fetchone()
    return row["cnt"] if row else 0


def get_today_sync_count(today_iso: str, user_id: int) -> int:
    return get_daily_sync_count(user_id, today_iso)


def log_sync(user_id: int, sync_date: str, items_processed: int) -> None:
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO sync_logs (user_id, sync_date, items_processed)
            VALUES (?, ?, ?)
            """,
            (user_id, sync_date, items_processed),
        )


def log_profile_sync(today_iso: str, items_processed: int, user_id: int) -> None:
    log_sync(user_id, today_iso, items_processed)


def build_master_dossier(user_id: int) -> str:
    items = get_all_items(user_id)
    grouped: dict[str, list[str]] = {}
    for item in items:
        normalized = item.get("normalized_json")
        if isinstance(normalized, str):
            try:
                normalized = json.loads(normalized)
            except json.JSONDecodeError:
                normalized = None
        content = json.dumps(normalized, ensure_ascii=False, indent=2) if normalized else (
            item.get("ai_summary") or item.get("raw_content") or ""
        ).strip()
        if content:
            grouped.setdefault(item["source"], []).append(
                f"### {item['title']}\n{content}"
            )
    sections = [
        f"## {source.upper()}\n\n" + "\n\n".join(entries)
        for source, entries in grouped.items()
    ]
    return "\n\n---\n\n".join(sections)


def save_clarification_answer(
    user_id: int,
    title: str,
    question: str,
    answer: str,
) -> bool:
    cleaned_answer = answer.strip()
    if not cleaned_answer:
        return False
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT id, ai_summary, raw_content, normalized_json FROM profile_items
            WHERE user_id = ? AND title = ? LIMIT 1
            """,
            (user_id, title),
        ).fetchone()
        if not row:
            return False
        base_text = (row["ai_summary"] or row["raw_content"] or "").strip()
        updated_summary = (
            f"{base_text}\nVerified User Clarification — "
            f"Q: {question.strip()} | A: {cleaned_answer}"
        ).strip()
        normalized = {}
        if row["normalized_json"]:
            try:
                normalized = json.loads(row["normalized_json"])
            except json.JSONDecodeError:
                normalized = {}
        elif base_text:
            normalized["ai_summary"] = base_text
        normalized["clarification"] = {
            "question": question.strip(),
            "answer": cleaned_answer,
        }
        conn.execute(
            """
            UPDATE profile_items
            SET ai_summary = ?, normalized_json = ?, needs_clarification = 0,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ? AND user_id = ?
            """,
            (
                updated_summary,
                json.dumps(normalized),
                row["id"],
                user_id,
            ),
        )
    return True


def _hydrate_rows(rows: list[sqlite3.Row]) -> list[dict]:
    results = []
    for row in rows:
        item = dict(row)
        item["metadata"] = json.loads(item.pop("metadata_json"))
        results.append(item)
    return results
