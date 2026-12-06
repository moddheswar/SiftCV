from src.db import build_master_dossier, init_db
from src.indexer import sync_dirty_profile_items

if __name__ == "__main__":
    init_db()

    # 1. Run the dirty-flag indexer
    result = sync_dirty_profile_items(max_daily_syncs=2)
    print("Sync Status:", result)

    # 2. Inspect the assembled Master Dossier (pure Python join, 0 tokens)
    dossier = build_master_dossier()
    print(f"\nMaster Dossier Word Count: {len(dossier.split())} words")
    print("=" * 60)
    print(dossier)