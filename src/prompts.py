from pydantic import BaseModel, Field


# ==============================================================================
# MODULE 2: Profile Dossier Extraction
# ==============================================================================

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
# ==============================================================================
# MODULE 3: JD Deconstruction, Clarification Check & Resume Synthesis
# ==============================================================================

class ClarificationQuestion(BaseModel):
    item_title: str = Field(
        description="Exact title of the project, hackathon, or profile item from the Master Dossier."
    )
    question: str = Field(
        description="One concise, specific question asking for missing metrics, scale, architecture, or role impact."
    )


class ClarificationPlan(BaseModel):
    target_role: str = Field(description="Normalized role title extracted from the Job Description.")
    key_jd_signals: list[str] = Field(
        description="Top 5-7 concrete technical skills, system concepts, or domain signals required by the JD."
    )
    needs_user_input: bool = Field(
        description="True ONLY if 1-3 high-relevance projects in the dossier are missing critical metrics or details needed to make the resume stand out for this JD."
    )
    questions: list[ClarificationQuestion] = Field(
        default_factory=list,
        description="At most 3 high-impact questions. Empty list if needs_user_input is false.",
    )


class ResumeHeader(BaseModel):
    full_name: str
    email: str = ""
    phone: str = ""
    location: str = ""
    links: list[str] = Field(
        default_factory=list,
        description="Clean profile/portfolio URLs (e.g. github.com/username, linkedin.com/in/username).",
    )


class ResumeEducation(BaseModel):
    institution: str
    degree: str
    graduation_date: str
    details: str = Field(default="", description="CGPA, coursework, or honors if present in dossier.")


class SkillGroup(BaseModel):
    category: str = Field(description="e.g., Languages, Frameworks, Databases & Cloud, Tools")
    items: list[str] = Field(description="Ordered with JD-matching technologies first.")


class ResumeProject(BaseModel):
    name: str
    tech_stack: list[str]
    url: str = ""
    bullets: list[str] = Field(
        description="2-3 crisp, action-verb impact bullets (max ~135 chars each). Strictly grounded in dossier facts."
    )


class TailoredResume(BaseModel):
    target_role: str
    header: ResumeHeader
    summary: str = Field(
        description="2-3 line targeted career summary (~240-320 chars) aligned to the JD."
    )
    education: ResumeEducation
    skills: list[SkillGroup]
    projects: list[ResumeProject] = Field(
        description="Top 3-4 highest-signal projects selected specifically for this JD."
    )
    achievements_and_cp: list[str] = Field(
        description="3-4 compact bullets covering competitive programming ratings/solved counts, hackathons, and verified certs."
    )


def build_clarification_prompt(master_dossier: str, job_description: str) -> str:
    return (
        "You are a senior technical recruiter reviewing a candidate's Master Dossier against a target Job Description.\n\n"
        f"=== TARGET JOB DESCRIPTION ===\n{job_description.strip()}\n\n"
        f"=== CANDIDATE MASTER DOSSIER ===\n{master_dossier}\n\n"
        "Task:\n"
        "1. Extract the exact target role and top 5-7 technical signals from the JD.\n"
        "2. Identify which projects/experiences in the Master Dossier fit this JD best.\n"
        "3. Check if any of those top matching projects lack concrete metrics (latency, throughput, users, accuracy), "
        "architectural clarity, or outcome details.\n"
        "4. If critical details are missing, set needs_user_input=true and ask at most 3 short, direct questions "
        "referencing the exact item_title from the dossier. If the dossier already has strong details, set needs_user_input=false."
    )


def build_tailor_resume_prompt(
    master_dossier: str,
    job_description: str,
    extra_notes: str = "",
) -> str:
    notes_block = f"\n=== ADDITIONAL VERIFIED USER ANSWERS ===\n{extra_notes}\n" if extra_notes.strip() else ""
    return (
        "You are an expert engineering resume writer creating a strict 1-page ATS-friendly resume.\n\n"
        f"=== TARGET JOB DESCRIPTION ===\n{job_description.strip()}\n\n"
        f"=== CANDIDATE MASTER DOSSIER ===\n{master_dossier}\n"
        f"{notes_block}\n"
        "Strict Rules:\n"
        "1. ZERO HALLUCINATION: Use ONLY technologies, numbers, projects, and facts explicitly present in the dossier or user answers.\n"
        "2. 1-PAGE BUDGET: Select the top 3-4 most relevant projects for this JD (2-3 bullets each, max ~135 chars per bullet) "
        "and 3-4 concise bullets for CP ratings, hackathons, and certifications so the entire resume fits cleanly on 1 page (~450-520 words).\n"
        "3. KEYWORD ALIGNMENT: Mirror exact JD terminology where truthful and reorder skills so JD-matched tools appear first.\n"
        "4. IMPACT FRAMING: Start every bullet with a strong past-tense engineering verb (Architected, Engineered, Implemented, Optimized) "
        "highlighting the technical mechanism and outcome."
    )