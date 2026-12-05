from src.db import get_all_items, init_db, upsert_item

if __name__ == "__main__":
    init_db()
    upsert_item(
        source="summary",
        title="Career Summary",
        raw_content="Backend and AI systems engineer specializing in FastAPI, distributed systems, and PostgreSQL.",
        metadata={"target_roles": ["SDE", "Backend Engineer"]},
        fetch_method="manual",
    )
    for item in get_all_items():
        print(item)