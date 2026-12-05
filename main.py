from src.db import get_all_items, init_db
from src.fetcher import fetch_github

if __name__ == "__main__":
    init_db()
    count = fetch_github("moddheswar")
    print(f"Synced {count} GitHub repositories.\n")

    for item in get_all_items():
        if item["source"] == "github":
            print(f"=== {item['title']} ===")
            print("Description:", item["metadata"]["description"])
            print("Has README :", item["metadata"]["has_readme"])
            print("Languages  :", item["metadata"]["languages"])
            print("Root Files :", item["metadata"]["root_files"])
            print("Content Preview:\n", item["raw_content"][:300], "\n")