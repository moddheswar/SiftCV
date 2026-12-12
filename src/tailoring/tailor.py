from src.core.db import build_master_dossier, get_user, save_clarification_answer
from src.core.llm_provider import FAST_MODEL, REASONING_MODEL, generate_structured
from src.tailoring.schemas import (
    ClarificationPlan,
    ResumeHeader,
    TailoredResume,
    build_clarification_prompt,
    build_tailor_resume_prompt,
)


def analyze_jd_and_check_gaps(
    user_id: int,
    jd_text: str,
    api_key: str | None = None,
) -> ClarificationPlan:
    """
    Pass 1: Compares the Master Dossier against the target JD and returns
    up to 3 targeted clarification questions if top-matching projects lack details.
    """
    dossier = build_master_dossier(user_id)
    if not dossier.strip():
        raise RuntimeError("Master Dossier is empty. Run Module 1 ingestion first.")

    prompt = build_clarification_prompt(
        master_dossier=dossier,
        job_description=jd_text,
    )
    return generate_structured(
        prompt=prompt,
        schema=ClarificationPlan,
        model=FAST_MODEL,
        temperature=0.1,
        api_key=api_key,
    )


def apply_user_answers(user_id: int, answers: list[dict[str, str]]) -> int:
    """
    Persists answered clarification questions back into SQLite profile_items
    so future resume generations automatically include those verified facts.
    Each item in qa_pairs should have: {"item_title": ..., "question": ..., "answer": ...}
    """
    saved = 0
    for qa in answers:
        if save_clarification_answer(
            user_id=user_id,
            title=qa.get("item_title", ""),
            question=qa.get("question", ""),
            answer=qa.get("answer", ""),
        ):
            saved += 1
    return saved


def generate_tailored_resume(
    user_id: int,
    jd_text: str,
    unpersisted_notes: str = "",
    api_key: str | None = None,
) -> TailoredResume:
    """
    Pass 2: Synthesizes the strict 1-page TailoredResume JSON from the updated Master Dossier.
    """
    dossier = build_master_dossier(user_id)
    if not dossier.strip():
        raise RuntimeError("Master Dossier is empty. Run Module 1 ingestion first.")

    prompt = build_tailor_resume_prompt(
        master_dossier=dossier,
        job_description=jd_text,
        extra_notes=unpersisted_notes,
    )
    resume = generate_structured(
        prompt=prompt,
        schema=TailoredResume,
        model=REASONING_MODEL,
        temperature=0.2,
        api_key=api_key,
    )
    if len(resume.projects) > 3:
        resume.projects = resume.projects[:3]
    user = get_user(user_id)
    if user:
        resume.header = ResumeHeader(
            full_name=user["full_name"],
            email=user.get("email") or "",
            phone=user.get("phone") or "",
            location=user.get("location") or "",
            links=user.get("links") or [],
        )
    return resume