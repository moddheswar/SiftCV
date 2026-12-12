from pydantic import BaseModel, Field


class NormalizedDossier(BaseModel):
    source_type: str = Field(description="Profile source type, such as github, resume, skills, or certification.")
    item_title: str = Field(description="Title of the source profile item.")
    summary: str = Field(description="Concise factual summary of this profile item.")
    facts: list[str] = Field(description="Grounded role, contribution, education, award, or other relevant facts.")
    technologies: list[str] = Field(description="Technologies explicitly present in the source.")
    metrics: list[str] = Field(description="Verified numeric results or scale stated in the source.")
    dates: list[str] = Field(description="Relevant dates explicitly present in the source.")
    links: list[str] = Field(description="URLs explicitly present in the source.")


class ItemDossierOutput(BaseModel):
    ai_summary: str = Field(
        description=(
            "Dense, detailed 120-250 word engineering fact sheet preserving ALL concrete technical details "
            "(problem solved, architecture, exact languages/frameworks/DBs, algorithms, edge cases handled, "
            "and verified metrics) while removing README installation fluff. Never invent unstated facts."
        )
    )
    needs_clarification: bool = Field(
        description=(
            "True ONLY if this looks like a real engineering project or competition whose problem statement, "
            "core technical implementation, or measurable outcome is missing/unclear from the raw data."
        )
    )
    normalized_json: NormalizedDossier = Field(
        description=(
            "Structured normalized facts for this source item. Keep keys factual and grounded; "
            "include name/title, summary, technologies, metrics, role, dates, links, and any "
            "missing fields without inventing values."
        )
    )


def build_dossier_prompt(source: str, title: str, raw_content: str) -> str:
    return (
        f"Source Type: {source}\n"
        f"Title: {title}\n"
        f"Raw Data:\n{raw_content or 'No content provided'}\n\n"
        "Task: Extract a dense, comprehensive technical dossier for this student profile item. "
        "Keep EVERY concrete technical detail—architecture, libraries, protocols, data structures, "
        "algorithms, concurrency/caching mechanisms, and exact numbers/ratings—so a downstream resume "
        "tailor has rich material to choose from. Strip out setup/installation boilerplate and badges. "
        "Use ONLY facts grounded in Raw Data. "
        "Set needs_clarification=true if this is a substantial project with sparse/missing description "
        "or missing outcomes so we can ask the student before writing their resume."
    )
