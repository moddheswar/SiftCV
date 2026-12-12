import argparse
import os
import sqlite3
import sys
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

from dotenv import load_dotenv
from google.genai import errors as genai_errors
import httpx
from pypdf.errors import PdfReadError

from src.core.db import (
    build_master_dossier,
    create_or_get_user,
    get_all_items,
    get_user,
    init_db,
    list_users,
)
from src.indexing.indexer import sync_dirty_profile_items
from src.ingestion.fetcher import fetch_github, ingest_resume_pdf, save_manual_resume
from src.rendering.renderer import render_one_page_resume
from src.tailoring.tailor import (
    analyze_jd_and_check_gaps,
    apply_user_answers,
    generate_tailored_resume,
)


def read_job_description(args: argparse.Namespace) -> str:
    if args.jd_file:
        path = Path(args.jd_file)
        if not path.is_file():
            raise FileNotFoundError(f"JD file not found: {path}")
        text = path.read_text(encoding="utf-8").strip()
    else:
        text = args.jd.strip() if args.jd else ""
        if not text and not args.non_interactive:
            print("Paste the target Job Description. Enter a blank line when finished:")
            lines = []
            while True:
                try:
                    line = input()
                except EOFError:
                    break
                if not line and lines and not lines[-1]:
                    break
                lines.append(line)
            text = "\n".join(lines).strip()
    if not text:
        raise ValueError("A Job Description is required via --jd or --jd-file.")
    return text


def get_or_create_user(args: argparse.Namespace) -> int:
    username = args.username.strip() if args.username else ""
    if not username and not args.non_interactive:
        for attempt in range(1, args.form_retries + 1):
            username = input(
                f"Username (required, attempt {attempt}/{args.form_retries}): "
            ).strip()
            if username:
                break
            print("Username cannot be empty. Please try again.")
    if not username:
        raise ValueError("A username is required.")

    existing = None
    for user in list_users():
        if user["username"] == username:
            existing = user
            break

    def collect(label: str, supplied: str | None, old_value: str = "") -> str:
        if supplied is not None:
            return supplied.strip()
        if args.non_interactive:
            return old_value
        prompt = f"{label}"
        if old_value:
            prompt += f" [{old_value}]"
        answer = input(prompt + ": ").strip()
        return answer or old_value

    existing_name = existing["full_name"] if existing else ""
    if args.full_name is not None:
        full_name = args.full_name.strip()
    elif existing_name:
        full_name = collect("Full name", None, existing_name)
    elif args.non_interactive:
        full_name = ""
    else:
        full_name = ""
        for attempt in range(1, args.form_retries + 1):
            if attempt > 1:
                print("Full name is required. Please complete the profile form.")
            full_name = input(
                f"Full name (required, attempt {attempt}/{args.form_retries}): "
            ).strip()
            if full_name:
                break
    if not full_name:
        raise ValueError("A full name is required for a new user.")
    email = collect("Email", args.email, (existing or {}).get("email") or "") or None
    phone = collect("Phone", args.phone, (existing or {}).get("phone") or "")
    location = collect("Location", args.location, (existing or {}).get("location") or "")
    if args.links is not None:
        links = [link.strip() for link in args.links if link.strip()]
    elif args.non_interactive:
        links = (existing or {}).get("links", [])
    else:
        old_links = ", ".join((existing or {}).get("links", []))
        value = input(f"Profile links (comma-separated){f' [{old_links}]' if old_links else ''}: ").strip()
        links = [link.strip() for link in value.split(",") if link.strip()] if value else (existing or {}).get("links", [])

    return create_or_get_user(
        username=username,
        full_name=full_name,
        email=email,
        phone=phone,
        location=location,
        links=links,
    )


def ingest_import_file(user_id: int, import_file: str) -> dict:
    path = Path(import_file)
    if not path.is_file():
        raise FileNotFoundError(f"Import file not found: {path}")
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return ingest_resume_pdf(
            user_id=user_id,
            pdf_path=path,
            label=path.stem,
        )
    if suffix in {".md", ".markdown", ".txt"}:
        text = path.read_text(encoding="utf-8").strip()
        if not text:
            raise ValueError(f"Import file is empty: {path}")
        return save_manual_resume(
            user_id=user_id,
            raw_text=text,
            label=path.stem,
            file_path=path,
        )
    raise ValueError("Unsupported import file type. Use PDF, Markdown, or text.")


def run_ingestion_with_retry(
    operation: Callable[[], Any],
    label: str,
    max_attempts: int,
    interactive: bool,
    update_input: Callable[[], None] | None = None,
) -> Any | None:
    expected_errors = (
        httpx.HTTPError,
        OSError,
        ValueError,
        RuntimeError,
        PdfReadError,
        sqlite3.Error,
    )
    for attempt in range(1, max_attempts + 1):
        try:
            return operation()
        except expected_errors as error:
            print(
                f"Unable to ingest {label} (attempt {attempt}/{max_attempts}): "
                f"{type(error).__name__}: {error}"
            )
            if attempt == max_attempts or not interactive:
                if attempt < max_attempts:
                    continue
                raise RuntimeError(
                    f"Ingestion failed for {label} after {attempt} attempt(s). "
                    "Correct the input and rerun with --ingestion-retries."
                ) from error
            answer = input("Retry this ingestion? [Y/n]: ").strip().lower()
            if answer in {"n", "no"}:
                return None
            if update_input:
                update_input()
    return None


def stored_refresh_sources(user_id: int) -> tuple[list[str], list[str]]:
    github_users: set[str] = set()
    resume_paths: set[str] = set()
    for item in get_all_items(user_id):
        metadata = item.get("metadata") or {}
        if item["source"] == "github":
            github_user = metadata.get("github_username")
            if not github_user:
                parts = urlparse(metadata.get("url", "")).path.strip("/").split("/")
                if len(parts) >= 2:
                    github_user = parts[0]
            if github_user:
                github_users.add(github_user)
        if item["source"] == "resume" and metadata.get("file_path"):
            resume_paths.add(metadata["file_path"])
    return sorted(github_users), sorted(resume_paths)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Ingest a real user profile, tailor it to a Job Description, and render a one-page PDF.",
        epilog=(
            "Common errors and causes:\n"
            "  Missing Gemini key: set GEMINI_API_KEY or GEMINI_API_KEYS in .env.\n"
            "  Missing username/name/source/JD: required intake data was not provided.\n"
            "  Resume/JD file errors: check the path, file type, and that the file has readable text.\n"
            "  Ingestion failure: GitHub, file, PDF, or SQLite operation failed; interactive mode offers retry.\n"
            "  Gemini/quota error: check API access/quota; unsynced data is not used to generate a resume.\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--username", help="Existing or new SiftCV username.")
    parser.add_argument("--full-name", help="Full name for a newly registered user.")
    parser.add_argument("--email", help="User email address.")
    parser.add_argument("--phone", help="User phone number.")
    parser.add_argument("--location", help="User location.")
    parser.add_argument("--links", nargs="*", help="User profile links.")
    parser.add_argument("--github", help="GitHub username to ingest live repositories.")
    parser.add_argument(
        "--import-file",
        "--resume-pdf",
        dest="import_file",
        help="Resume PDF, Markdown, or text file to ingest.",
    )
    parser.add_argument("--jd", help="Job Description text.")
    parser.add_argument("--jd-file", help="Path to a Job Description text file.")
    parser.add_argument("--output", default="tailored_resume.pdf", help="PDF output filename.")
    parser.add_argument(
        "--non-interactive",
        action="store_true",
        help="Do not prompt for missing clarification answers or user details.",
    )
    parser.add_argument("--max-daily-syncs", type=int, default=3)
    parser.add_argument(
        "--form-retries",
        type=int,
        default=3,
        help="Number of retries for required username and name fields.",
    )
    parser.add_argument(
        "--ingestion-retries",
        type=int,
        default=3,
        help="Maximum attempts for GitHub and resume ingestion.",
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Re-fetch previously stored GitHub/resume sources for this user.",
    )
    parser.add_argument(
        "--refresh-only",
        action="store_true",
        help="Refresh and index stored profile sources without requiring a Job Description.",
    )
    parser.add_argument(
        "--reindex-only",
        action="store_true",
        help="Index already-ingested dirty profile data without re-fetching its sources.",
    )
    return parser


def main() -> int:
    load_dotenv()
    args = build_parser().parse_args()
    if args.form_retries < 1:
        raise ValueError("--form-retries must be at least 1.")
    if args.ingestion_retries < 1:
        raise ValueError("--ingestion-retries must be at least 1.")
    if args.reindex_only:
        args.refresh_only = True
        args.refresh = False
    elif args.refresh_only:
        args.refresh = True

    api_keys = os.getenv("GEMINI_API_KEY") or os.getenv("GEMINI_API_KEYS")
    if not api_keys:
        raise RuntimeError(
            "Missing GEMINI_API_KEY or GEMINI_API_KEYS. Add the key to .env before running SiftCV."
        )

    init_db()
    user_id = get_or_create_user(args)

    interactive = not args.non_interactive
    saved_items = get_all_items(user_id)
    if args.refresh:
        saved_github_users, saved_resume_paths = stored_refresh_sources(user_id)
    else:
        saved_github_users, saved_resume_paths = [], []

    github_usernames = [args.github] if args.github else saved_github_users
    if not github_usernames and interactive and not args.refresh:
        entered = input("GitHub username to import/refresh (leave blank to skip): ").strip()
        if entered:
            github_usernames = [entered]
    resume_paths = [args.import_file] if args.import_file else saved_resume_paths
    if not resume_paths and interactive and not args.refresh:
        entered_path = input(
            "Resume file path (PDF, Markdown, or text; leave blank to skip): "
        ).strip()
        if entered_path:
            resume_paths = [entered_path]

    for form_attempt in range(1, args.form_retries + 1):
        if github_usernames or resume_paths or (saved_items and not args.refresh):
            break
        if not interactive:
            raise ValueError(
                "No profile source provided. Specify --github or --import-file."
            )
        print(
            "Profile source is required before tailoring. Enter a GitHub username "
            "and/or resume file path."
        )
        github_value = input(
            f"GitHub username (attempt {form_attempt}/{args.form_retries}, blank to skip): "
        ).strip()
        resume_value = input(
            f"Resume file path (attempt {form_attempt}/{args.form_retries}, blank to skip): "
        ).strip()
        if github_value:
            github_usernames = [github_value]
        if resume_value:
            resume_paths = [resume_value]
    if not github_usernames and not resume_paths and (not saved_items or args.refresh):
        raise ValueError(
            "Profile intake is incomplete: provide a GitHub username or a resume file."
        )

    ingestion_failures: list[str] = []
    for github_username in github_usernames:
        github_input = [github_username]

        def update_github_input() -> None:
            replacement = input(
                f"GitHub username to retry [{github_input[0]}]: "
            ).strip()
            if replacement:
                github_input[0] = replacement

        print(f"Ingesting GitHub user '{github_input[0]}' for user_id={user_id}...")
        fetched = run_ingestion_with_retry(
            lambda: fetch_github(
                user_id=user_id,
                username=github_input[0],
                token=os.getenv("GITHUB_TOKEN"),
            ),
            label=f"GitHub profile '{github_input[0]}'",
            max_attempts=args.ingestion_retries,
            interactive=interactive,
            update_input=update_github_input if interactive else None,
        )
        if fetched is not None:
            print(f"Ingested {fetched} repositories.")
        else:
            ingestion_failures.append(f"GitHub profile '{github_username}'")

    for resume_path in resume_paths:
        resume_input = [resume_path]

        def update_resume_input() -> None:
            replacement = input(
                f"Resume file path to retry [{resume_input[0]}]: "
            ).strip()
            if replacement:
                resume_input[0] = replacement

        metadata = run_ingestion_with_retry(
            lambda: ingest_import_file(user_id, resume_input[0]),
            label=f"resume file '{resume_input[0]}'",
            max_attempts=args.ingestion_retries,
            interactive=interactive,
            update_input=update_resume_input if interactive else None,
        )
        if metadata is None:
            ingestion_failures.append(f"resume file '{resume_input[0]}'")
            continue
        print(
            f"Ingested resume file: {resume_input[0]} "
            f"({metadata.get('char_count', 0)} characters)"
        )
        embedded_links = metadata.get("embedded_links", [])
        if embedded_links:
            user = get_user(user_id)
            if user:
                merged_links = list(dict.fromkeys([*(user.get("links") or []), *embedded_links]))
                create_or_get_user(
                    username=user["username"],
                    full_name=user["full_name"],
                    email=user.get("email"),
                    phone=user.get("phone") or "",
                    location=user.get("location") or "",
                    links=merged_links,
                )
                print(f"Added {len(embedded_links)} embedded resume link(s) to the profile.")

    sync_result = sync_dirty_profile_items(
        user_id=user_id,
        max_daily_syncs=args.max_daily_syncs,
    )
    print(f"Profile sync: {sync_result}")

    if ingestion_failures:
        failed_sources = ", ".join(ingestion_failures)
        if args.refresh_only:
            raise RuntimeError(
                f"Profile refresh incomplete; these sources were not refreshed: {failed_sources}."
            )
        print(
            f"Warning: these sources were not refreshed: {failed_sources}. "
            "Continuing with previously stored profile data."
        )

    if sync_result.get("status") == "quota_reached":
        from src.core.db import get_dirty_items

        if get_dirty_items(user_id):
            raise RuntimeError(
                "Gemini profile indexing quota is exhausted and this user's profile still has "
                "unsynced items. Retry after the quota resets."
            )

    if args.refresh_only:
        print(f"Profile data refreshed and indexed for user_id={user_id}.")
        return 0

    jd_text = read_job_description(args)
    dossier = build_master_dossier(user_id)
    if not dossier.strip():
        raise RuntimeError(
            "No profile data is available for this user. Use --github or --import-file before generating a resume."
        )

    plan = analyze_jd_and_check_gaps(
        user_id=user_id,
        jd_text=jd_text,
    )
    if plan.needs_user_input and plan.questions:
        answers = []
        if args.non_interactive:
            print("Clarifications requested, but --non-interactive skips unanswered questions.")
        else:
            for question in plan.questions:
                answer = input(
                    f"{question.item_title}: {question.question}\n"
                    "Verified answer (leave blank to skip): "
                ).strip()
                if answer:
                    answers.append(
                        {
                            "item_title": question.item_title,
                            "question": question.question,
                            "answer": answer,
                        }
                    )
        if answers:
            saved = apply_user_answers(user_id=user_id, answers=answers)
            print(f"Saved {saved} verified clarification answer(s).")

    resume = generate_tailored_resume(
        user_id=user_id,
        jd_text=jd_text,
    )
    result = render_one_page_resume(
        resume,
        output_filename=Path(args.output).name,
        user_id=user_id,
    )
    print(f"Generated PDF: {result['output_path']}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (
        OSError,
        RuntimeError,
        ValueError,
        sqlite3.Error,
        genai_errors.APIError,
    ) as error:
        print(f"Error: {error}", file=sys.stderr)
        raise SystemExit(2) from error
