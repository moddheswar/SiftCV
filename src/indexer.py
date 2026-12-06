import os
from datetime import date
from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel, Field
from src.db import (
    get_dirty_items,
    get_today_sync_count,
    log_profile_sync,
    mark_item_indexed,
)

load_dotenv()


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


def _get_genai_client(api_key: str | None = None) -> genai.Client:
    key = api_key or os.getenv("GEMINI_API_KEY")
    if not key:
        pool = os.getenv("GEMINI_API_KEYS", "")
        keys = [k.strip() for k in pool.split(",") if k.strip()]
        if keys:
            key = keys[0]
    if not key:
        raise RuntimeError("Missing GEMINI_API_KEY in environment or .env file.")
    return genai.Client(api_key=key)


def sync_dirty_profile_items(
    max_daily_syncs: int = 2,
    api_key: str | None = None,
    model: str = "gemini-3.5-flash-lite",
) -> dict:
    """
    Distills only unindexed (is_indexed == 0) rows into dense engineering dossiers.
    Enforces the daily sync limit and spends 0 tokens when no dirty rows exist.
    """
    dirty_items = get_dirty_items()
    if not dirty_items:
        return {
            "status": "up_to_date",
            "processed": 0,
            "message": "All profile items are already indexed. Zero tokens spent.",
        }

    today_str = date.today().isoformat()
    used_today = get_today_sync_count(today_str)
    if used_today >= max_daily_syncs:
        return {
            "status": "quota_reached",
            "processed": 0,
            "used_today": used_today,
            "max_daily_syncs": max_daily_syncs,
            "message": f"Daily update limit ({max_daily_syncs}/day) reached. Existing profile data remains usable.",
        }

    client = _get_genai_client(api_key=api_key)
    processed_count = 0
    flagged_for_questions: list[str] = []

    for item in dirty_items:
        prompt = (
            f"Source Type: {item['source']}\n"
            f"Title: {item['title']}\n"
            f"Raw Data:\n{item['raw_content'] or 'No content provided'}\n\n"
            "Task: Extract a dense, comprehensive technical dossier for this student profile item. "
            "Keep EVERY concrete technical detail—architecture, libraries, protocols, data structures, "
            "algorithms, concurrency/caching mechanisms, and exact numbers/ratings—so a downstream resume "
            "tailor has rich material to choose from. Strip out setup/installation boilerplate and badges. "
            "Use ONLY facts grounded in Raw Data. "
            "Set needs_clarification=true if this is a substantial project with sparse/missing description "
            "or missing outcomes so we can ask the student before writing their resume."
        )

        response = client.models.generate_content(
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=ItemDossierOutput,
                temperature=0.1,
            ),
        )

        parsed: ItemDossierOutput = response.parsed
        mark_item_indexed(
            item_id=item["id"],
            ai_summary=parsed.ai_summary.strip(),
            needs_clarification=parsed.needs_clarification,
        )
        processed_count += 1
        if parsed.needs_clarification:
            flagged_for_questions.append(item["title"])

    log_profile_sync(today_str, processed_count)

    return {
        "status": "synced",
        "processed": processed_count,
        "used_today": used_today + 1,
        "max_daily_syncs": max_daily_syncs,
        "needs_clarification_titles": flagged_for_questions,
    }