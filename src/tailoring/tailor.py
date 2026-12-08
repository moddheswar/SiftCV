from src.core.db import build_master_dossier, save_clarification_answer
from src.core.llm_provider import FAST_MODEL, REASONING_MODEL, generate_structured
from src.tailoring.schemas import (
    ClarificationPlan,
    TailoredResume,
    build_clarification_prompt,
    build_tailor_resume_prompt,
)


def analyze_jd_and_check_gaps(
    job_description: str,
    api_key: str | None = None,
) -> ClarificationPlan:
    """
    Pass 1: Compares the Master Dossier against the target JD and returns
    up to 3 targeted clarification questions if top-matching projects lack details.
    """
    dossier = build_master_dossier()
    if not dossier.strip():
        raise RuntimeError("Master Dossier is empty. Run Module 1 ingestion first.")

    prompt = build_clarification_prompt(
        master_dossier=dossier,
        job_description=job_description,
    )
    return generate_structured(
        prompt=prompt,
        schema=ClarificationPlan,
        model=FAST_MODEL,
        temperature=0.1,
        api_key=api_key,
    )


def apply_user_answers(qa_pairs: list[dict[str, str]]) -> int:
    """
    Persists answered clarification questions back into SQLite profile_items
    so future resume generations automatically include those verified facts.
    Each item in qa_pairs should have: {"item_title": ..., "question": ..., "answer": ...}
    """
    saved = 0
    for qa in qa_pairs:
        if save_clarification_answer(
            title=qa.get("item_title", ""),
            question=qa.get("question", ""),
            answer=qa.get("answer", ""),
        ):
            saved += 1
    return saved


def generate_tailored_resume(
    job_description: str,
    unpersisted_notes: str = "",
    api_key: str | None = None,
) -> TailoredResume:
    """
    Pass 2: Synthesizes the strict 1-page TailoredResume JSON from the updated Master Dossier.
    """
    dossier = build_master_dossier()
    if not dossier.strip():
        raise RuntimeError("Master Dossier is empty. Run Module 1 ingestion first.")

    prompt = build_tailor_resume_prompt(
        master_dossier=dossier,
        job_description=job_description,
        extra_notes=unpersisted_notes,
    )
    return generate_structured(
        prompt=prompt,
        schema=TailoredResume,
        model=REASONING_MODEL,
        temperature=0.2,
        api_key=api_key,
    )