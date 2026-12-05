from src.db import get_all_items, init_db
from src.fetcher import ingest_resume_pdf, save_manual_resume

if __name__ == "__main__":
    init_db()

    # Test with a PDF path (or switch to save_manual_resume if you don't have one handy)
    try:
        meta = ingest_resume_pdf("my_resume.pdf")
        print("Parsed PDF metadata:", meta)
    except FileNotFoundError:
        save_manual_resume("Education: B.E. ECE, St. Joseph's College of Engineering (2028)...")
        print("Saved manual resume fallback.")

    for item in get_all_items():
        if item["source"] == "resume":
            print("\n--- Extracted Resume Text (First 400 chars) ---")
            print(item["raw_content"][:400])