from src.db import get_all_items, init_db
from src.manual_inputs import (
    save_certification,
    save_hackathon,
    save_manual_skills,
    save_personal_summary,
)

if __name__ == "__main__":
    init_db()

    save_hackathon(
        event_name="Kurukshetra 2026 - K!ode Wars",
        project_name="Algorithmic Problem Solving",
        outcome="Participant",
        tech_stack=["Java", "C++"],
        description="Competed in timed algorithmic and data-structures challenges at CEG, Anna University.",
        year="2026",
    )

    save_certification(
        cert_name="Python Foundation Certification",
        issuer="Infosys Springboard",
        verify_url="https://infyspringboard.onwingspan.com/verify/example",
        issue_date="2026",
        skills_covered=["Python", "OOP", "Data Structures"],
    )

    save_manual_skills(
        languages=["Python", "Java", "C", "C++", "SQL", "JavaScript"],
        frameworks=["FastAPI", "React", "Next.js", "PyTorch", "LangGraph"],
        databases_cloud=["PostgreSQL", "Redis", "Supabase", "Docker", "AWS EC2"],
        tools=["Git", "Linux", "uv"],
    )

    save_personal_summary(
        summary_text="Electronics and Communication Engineering undergraduate specializing in high-concurrency backend systems, distributed caching, and applied AI pipelines.",
        target_roles=["Software Engineer Intern", "Backend Engineer"],
        education_line="B.E. Electronics & Communication Engineering — St. Joseph's College of Engineering (Expected Mar 2028)",
        contact_links={"github": "https://github.com/moddheswar"},
    )

    # Print summary count per source in SQLite
    items = get_all_items()
    by_source: dict[str, int] = {}
    for item in items:
        by_source[item["source"]] = by_source.get(item["source"], 0) + 1

    print("=== Module 1 Complete: Master Profile Summary ===")
    for src, count in sorted(by_source.items()):
        print(f"  {src:<12}: {count} item(s)")