from pydantic import BaseModel, Field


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
    links: list[str] = Field(default_factory=list)


class ResumeEducation(BaseModel):
    institution: str
    degree: str
    graduation_date: str
    details: str = Field(default="", description="CGPA, coursework, or honors if present in dossier.")


class SkillGroup(BaseModel):
    category: str
    items: list[str]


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
    summary: str
    education: ResumeEducation
    skills: list[SkillGroup]
    projects: list[ResumeProject]
    achievements_and_cp: list[str]


def build_clarification_prompt(master_dossier: str, job_description: str) -> str:
    return (
        "You are a senior technical recruiter reviewing a candidate's Master Dossier against a target Job Description.\n\n"
        f"=== TARGET JOB DESCRIPTION ===\n{job_description.strip()}\n\n"
        f"=== CANDIDATE MASTER DOSSIER ===\n{master_dossier}\n\n"
        "Task:\n"
        "1. Extract the exact target role and top 5-7 technical signals from the JD.\n"
        "2. Identify which projects/experiences in the Master Dossier fit this JD best.\n"
        "3. Check if any of those top matching projects lack concrete metrics, architectural clarity, or outcome details.\n"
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
        "2. 1-PAGE BUDGET: Select the top 3-4 most relevant projects (2-3 bullets each) and 3-4 concise achievement bullets.\n"
        "3. KEYWORD ALIGNMENT: Mirror exact JD terminology where truthful and reorder skills so JD-matched tools appear first.\n"
        "4. IMPACT FRAMING: Start every bullet with a strong past-tense engineering verb."
    )
