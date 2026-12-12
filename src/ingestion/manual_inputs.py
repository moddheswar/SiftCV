from src.core.db import upsert_item


def save_hackathon(
    user_id: int,
    event_name: str,
    project_name: str,
    outcome: str,
    tech_stack: list[str],
    description: str,
    year: str = "2026",
) -> dict:
    """Stores a hackathon or coding competition entry."""
    raw_content = (
        f"Hackathon/Competition: {event_name} ({year}) | Outcome: {outcome}\n"
        f"Project: {project_name}\n"
        f"Tech Stack: {', '.join(tech_stack)}\n"
        f"Details: {description.strip()}"
    )
    metadata = {
        "event_name": event_name,
        "project_name": project_name,
        "outcome": outcome,
        "tech_stack": tech_stack,
        "year": year,
    }
    upsert_item(
        user_id=user_id,
        source="hackathon",
        title=f"{event_name} - {project_name}",
        raw_content=raw_content,
        metadata=metadata,
        fetch_method="manual",
    )
    return metadata


def save_certification(
    user_id: int,
    cert_name: str,
    issuer: str,
    verify_url: str | None = None,
    issue_date: str = "",
    skills_covered: list[str] | None = None,
) -> dict:
    """Stores a certification with an optional Credly or verifiable URL."""
    skills = skills_covered or []
    verify_part = f" | Verify: {verify_url}" if verify_url else ""
    date_part = f" ({issue_date})" if issue_date else ""

    raw_content = (
        f"Certification: {cert_name} by {issuer}{date_part}{verify_part}\n"
        f"Skills: {', '.join(skills) if skills else 'General'}"
    )
    metadata = {
        "cert_name": cert_name,
        "issuer": issuer,
        "verify_url": verify_url,
        "issue_date": issue_date,
        "skills_covered": skills,
    }
    upsert_item(
        user_id=user_id,
        source="cert",
        title=cert_name,
        raw_content=raw_content,
        metadata=metadata,
        fetch_method="manual",
    )
    return metadata


def save_manual_skills(
    user_id: int,
    languages: list[str],
    frameworks: list[str],
    databases_cloud: list[str],
    tools: list[str],
) -> dict:
    """Stores categorized technical skills entered or curated by the user."""
    all_sections = []
    if languages:
        all_sections.append(f"Languages: {', '.join(languages)}")
    if frameworks:
        all_sections.append(f"Frameworks: {', '.join(frameworks)}")
    if databases_cloud:
        all_sections.append(f"Databases & Cloud: {', '.join(databases_cloud)}")
    if tools:
        all_sections.append(f"Tools: {', '.join(tools)}")

    raw_content = "\n".join(all_sections)
    metadata = {
        "languages": languages,
        "frameworks": frameworks,
        "databases_cloud": databases_cloud,
        "tools": tools,
    }
    upsert_item(
        user_id=user_id,
        source="skills",
        title="Curated Technical Skills",
        raw_content=raw_content,
        metadata=metadata,
        fetch_method="manual",
    )
    return metadata


def save_personal_summary(
    user_id: int,
    summary_text: str,
    target_roles: list[str],
    education_line: str = "",
    contact_links: dict[str, str] | None = None,
) -> dict:
    """Stores the user's career summary, target roles, education, and header contact links."""
    cleaned = summary_text.strip()
    metadata = {
        "target_roles": target_roles,
        "education_line": education_line,
        "contact_links": contact_links or {},
    }
    upsert_item(
        user_id=user_id,
        source="summary",
        title="Personal Summary",
        raw_content=cleaned,
        metadata=metadata,
        fetch_method="manual",
    )
    return metadata