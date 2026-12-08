from src.core.db import init_db
from src.indexing.indexer import sync_dirty_profile_items
from src.rendering.renderer import render_one_page_resume
from src.tailoring.tailor import (
    analyze_jd_and_check_gaps,
    apply_user_answers,
    generate_tailored_resume,
)

SAMPLE_JD = """
Software Engineer Intern (Backend & Distributed Systems)
We are looking for an engineering intern experienced in Python (FastAPI), PostgreSQL,
and Redis caching/locking to build high-concurrency APIs and background workers.
Familiarity with Docker, Linux, and strong Data Structures & Algorithms is a plus.
"""

if __name__ == "__main__":
    init_db()

    # 1. Module 2: Index only unindexed (dirty) profile items
    sync_status = sync_dirty_profile_items(max_daily_syncs=2)
    print("Module 2 Sync:", sync_status, "\n")

    # 2. Module 3 (Pass 1): Check for missing project metrics/details
    plan = analyze_jd_and_check_gaps(SAMPLE_JD)
    print(f"Target Role: {plan.target_role}")
    print(f"JD Signals : {plan.key_jd_signals}\n")

    if plan.needs_user_input and plan.questions:
        print("=== Clarification Questions ===")
        qa_responses = []
        for q in plan.questions:
            print(f"[{q.item_title}] {q.question}")
            ans = input("Your answer (or press Enter to skip): ").strip()
            if ans:
                qa_responses.append(
                    {"item_title": q.item_title, "question": q.question, "answer": ans}
                )
        if qa_responses:
            apply_user_answers(qa_responses)

    # 3. Module 3 (Pass 2): Generate tailored Resume JSON
    tailored_resume = generate_tailored_resume(SAMPLE_JD)

    # 4. Module 4: Compile strict 1-page Typst PDF
    render_result = render_one_page_resume(tailored_resume)
    print("\nModule 4 Render Result:", render_result)