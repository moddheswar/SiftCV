from datetime import date
from src.core.db import (
    get_dirty_items,
    get_today_sync_count,
    log_profile_sync,
    mark_item_indexed,
)
from src.core.llm_provider import FAST_MODEL, generate_structured
from src.indexing.schemas import ItemDossierOutput, build_dossier_prompt


def sync_dirty_profile_items(
    user_id: int,
    max_daily_syncs: int = 3,
    api_key: str | None = None,
    model: str = FAST_MODEL,
) -> dict:
    """
    Distills only unindexed (is_indexed == 0) rows into dense engineering dossiers.
    Enforces the daily sync limit and spends 0 tokens when no dirty rows exist.
    """
    dirty_items = get_dirty_items(user_id)
    if not dirty_items:
        return {
            "status": "up_to_date",
            "processed": 0,
            "message": "All profile items are already indexed. Zero tokens spent.",
        }

    today_str = date.today().isoformat()
    used_today = get_today_sync_count(today_str, user_id)
    if used_today >= max_daily_syncs:
        return {
            "status": "quota_reached",
            "processed": 0,
            "used_today": used_today,
            "max_daily_syncs": max_daily_syncs,
            "message": f"Daily update limit ({max_daily_syncs}/day) reached. Existing profile data remains usable.",
        }

    processed_count = 0
    flagged_for_questions: list[str] = []

    for item in dirty_items:
        prompt = build_dossier_prompt(
            source=item["source"],
            title=item["title"],
            raw_content=item["raw_content"] or "",
        )
        parsed = generate_structured(
            prompt=prompt,
            schema=ItemDossierOutput,
            model=model,
            temperature=0.1,
            api_key=api_key,
        )

        mark_item_indexed(
            user_id=user_id,
            item_id=item["id"],
            ai_summary=parsed.ai_summary.strip(),
            needs_clarification=parsed.needs_clarification,
            normalized_json=parsed.normalized_json.model_dump(mode="json"),
        )
        processed_count += 1
        if parsed.needs_clarification:
            flagged_for_questions.append(item["title"])

    log_profile_sync(today_str, processed_count, user_id)

    return {
        "status": "synced",
        "processed": processed_count,
        "used_today": used_today + 1,
        "max_daily_syncs": max_daily_syncs,
        "needs_clarification_titles": flagged_for_questions,
    }