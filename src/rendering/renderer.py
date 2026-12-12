import io
import re
from pathlib import Path
import typst
from pypdf import PdfReader
from src.tailoring.schemas import TailoredResume

TEMPLATE_PATH = Path("templates/resume.typ")
OUTPUT_DIR = Path("output")

# Progressive layout presets from comfortable -> compact before trimming content
LAYOUT_PRESETS = [
    {"font_size": "9.8", "margin_x": "0.43", "margin_y": "0.39", "item_gap": "3.2"},
    {"font_size": "9.3", "margin_x": "0.38", "margin_y": "0.33", "item_gap": "2.3"},
    {"font_size": "8.9", "margin_x": "0.34", "margin_y": "0.29", "item_gap": "1.5"},
]


def _compile_and_count_pages(resume: TailoredResume, preset: dict[str, str]) -> tuple[bytes, int]:
    """Compiles TailoredResume JSON with Typst in memory and returns (pdf_bytes, page_count)."""
    sys_inputs = {
        "data": resume.model_dump_json(),
        **preset,
    }
    pdf_bytes = typst.compile(
        str(TEMPLATE_PATH),
        sys_inputs=sys_inputs,
    )
    reader = PdfReader(io.BytesIO(pdf_bytes))
    return pdf_bytes, len(reader.pages)


def _trim_lowest_priority_item(resume: TailoredResume) -> bool:
    """
    Deterministically trims 1 lowest-priority bullet if the resume still overflows 1 page
    even at the tightest typography preset. Returns True if something was trimmed.
    """
    # 1. Trim last bullet from the lowest-ranked project (that still has >2 bullets)
    for proj in reversed(resume.projects):
        if len(proj.bullets) > 2:
            proj.bullets.pop()
            return True

    # Keep a role's two strongest bullets before trimming smaller sections.
    for role in reversed(resume.experience):
        if len(role.bullets) > 2:
            role.bullets.pop()
            return True

    # 2. Trim last achievement/CP bullet (keeping at least 2)
    if len(resume.achievements_and_cp) > 2:
        resume.achievements_and_cp.pop()
        return True

    if len(resume.hackathons) > 1:
        resume.hackathons.pop()
        return True

    if resume.hackathons:
        resume.hackathons.pop()
        return True

    if len(resume.certificates) > 1:
        resume.certificates.pop()
        return True

    if resume.certificates:
        resume.certificates.pop()
        return True

    # Retain at least two projects while making room for the rest of the resume.
    if len(resume.projects) > 2:
        resume.projects.pop()
        return True

    return False


def _slugify_role(role: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", role.strip().lower()).strip("_")
    return slug or "tailored"


def render_one_page_resume(
    resume: TailoredResume,
    output_filename: str | None = None,
    user_id: int | None = None,
) -> dict:
    """
    Compiles TailoredResume into a strict 1-page ATS-friendly PDF under output/.
    Automatically adjusts typography density and trims overflow if page_count > 1.
    """
    if not TEMPLATE_PATH.exists():
        raise FileNotFoundError(f"Missing Typst template at {TEMPLATE_PATH}")

    working_copy = resume.model_copy(deep=True)
    trimmed_steps = 0

    while True:
        for preset_idx, preset in enumerate(LAYOUT_PRESETS):
            pdf_bytes, page_count = _compile_and_count_pages(working_copy, preset)
            if page_count == 1:
                out_dir = OUTPUT_DIR / f"user_{user_id}" if user_id is not None else OUTPUT_DIR
                out_dir.mkdir(parents=True, exist_ok=True)
                filename = output_filename or f"resume_{_slugify_role(working_copy.target_role)}.pdf"
                out_path = out_dir / filename
                out_path.write_bytes(pdf_bytes)

                return {
                    "status": "success",
                    "output_path": str(out_path),
                    "pages": 1,
                    "preset_used": preset_idx,
                    "trimmed_steps": trimmed_steps,
                }

        # Still > 1 page even on tightest preset -> trim 1 low-priority item and retry
        if not _trim_lowest_priority_item(working_copy):
            # Fallback save if nothing left to trim
            out_dir = OUTPUT_DIR / f"user_{user_id}" if user_id is not None else OUTPUT_DIR
            out_dir.mkdir(parents=True, exist_ok=True)
            filename = output_filename or f"resume_{_slugify_role(working_copy.target_role)}.pdf"
            out_path = out_dir / filename
            out_path.write_bytes(pdf_bytes)
            return {
                "status": "overflow_warning",
                "output_path": str(out_path),
                "pages": page_count,
                "preset_used": len(LAYOUT_PRESETS) - 1,
                "trimmed_steps": trimmed_steps,
            }
        trimmed_steps += 1