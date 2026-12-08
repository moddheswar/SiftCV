"""Deterministic page-budget helpers for tailored resume sections."""


def allocate_page_budget(
    project_count: int,
    achievement_count: int,
    max_projects: int = 4,
    max_project_bullets: int = 3,
    max_achievements: int = 4,
) -> dict[str, int]:
    """Returns conservative section limits that fit a single resume page."""
    return {
        "projects": min(project_count, max_projects),
        "project_bullets": max_project_bullets,
        "achievements": min(achievement_count, max_achievements),
    }
