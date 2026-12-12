# SiftCV

SiftCV builds grounded, one-page resumes for a specific job description from a user's ingested profile. It stores profiles per user in SQLite, uses Gemini structured outputs to normalize profile facts and tailor resumes, then renders and verifies the PDF with Typst and pypdf.

## Pipeline

1. **User profile and ingestion** — Collects contact details and profile links, then optionally imports a GitHub account and a resume PDF, Markdown, or text file.
2. **Profile indexing** — Uses Gemini to normalize dirty profile items into structured factual dossiers stored for that user.
3. **JD analysis and clarification** — Compares the user's dossier with the supplied job description and asks for missing facts when needed.
4. **Resume tailoring and rendering** — Generates a grounded `TailoredResume` and writes the PDF under `output/user_<id>/`.

Data is scoped by `user_id`. The SQLite database is `siftcv.db` in the current working directory. Resume contact details and links come from that user's database record; profile facts come from that user's indexed items. Generated PDFs are stored under `output/user_<id>/`.

## Project Layout

- `main.py` — Interactive and argument-based end-to-end CLI.
- `src/core/db.py` — SQLite schema, migrations, user records, profile items, and sync logs.
- `src/ingestion/` — GitHub, resume, PDF, and manual profile ingestion.
- `src/indexing/` — Gemini structured-output normalization and per-user sync quotas.
- `src/tailoring/` — JD analysis, clarification persistence, and resume generation.
- `src/rendering/` and `templates/resume.typ` — Typst rendering and one-page overflow handling.
- `tests/test_pipeline.py` — Offline tests for user intake, SQLite isolation, retries, and rendering.

## Setup

Requirements: Python 3.12+, `uv`, and a Google AI Studio API key.

```powershell
uv sync
'GEMINI_API_KEY="your_api_key_here"' | Set-Content .env
```

For quota rotation, you may instead set `GEMINI_API_KEYS` to a comma-separated list of keys. GitHub ingestion can also use `GITHUB_TOKEN`. Keep credentials private; `.env` is ignored by Git.

## Run

Start interactive profile intake. SiftCV asks for the username, required full name for a new user, contact fields and links, optional source files, then the job description:

```powershell
uv run main.py
```

Provide profile and job details through CLI options. Add `--non-interactive` to suppress prompts, including prompts for optional contact fields and clarification answers:

```powershell
uv run main.py --username yourname --full-name "Your Name" --email you@example.com --phone "555-0100" --location "City, Country" --links https://example.com --github githubname --import-file "C:\path\to\resume.pdf" --jd-file "C:\path\to\job-description.txt" --non-interactive
```

Supported resume imports: PDF, Markdown, and plain text. A PDF must contain selectable text. For an existing username, stored contact details are reused when optional values are omitted.

Useful options:

- `--output tailored_resume.pdf` — choose the output filename.
- `--refresh` — re-fetch saved GitHub/resume sources, then continue through tailoring.
- `--refresh-only` — re-fetch and index saved sources without requiring a job description.
- `--reindex-only` — index already-ingested dirty items without fetching sources again.
- `--form-retries 3` — limit attempts to complete required username/name/source fields.
- `--ingestion-retries 3` — limit attempts for GitHub and resume ingestion.
- `--max-daily-syncs 3` — set the maximum number of profile items indexed per day for the user.
- `--non-interactive` — disable prompts; required fields and sources must be provided as options or already stored. Unanswered clarification questions are skipped.

Run offline checks:

```powershell
uv run python -m compileall -q src main.py tests
uv run python -m unittest discover -s tests -v
```

## Error Handling

Errors are printed to the terminal. Handled CLI errors (`OSError`, `RuntimeError`, `ValueError`, SQLite errors, and Gemini API errors) are written to stderr with an `Error:` prefix and exit code 2. Ingestion also catches HTTP and PDF-read errors so it can report the failure and offer a retry. Run `uv run main.py --help` to see the short error summary.

| Error or condition | Why it occurs | What SiftCV does |
|---|---|---|
| Missing `GEMINI_API_KEY` / `GEMINI_API_KEYS` | Gemini is required for dossier indexing and resume generation. | Stops before creating/updating a user profile and tells you to configure `.env`. |
| Missing username or full name | A user record needs an identity. | Interactive mode prompts again up to `--form-retries`; otherwise shows the required-field error. |
| Missing GitHub/resume source for a new profile | There are no facts to index or tailor. | Prompts again in interactive mode; non-interactive mode shows which source options are required. |
| Resume path missing, unsupported extension, empty text, or unreadable/scanned PDF | The source cannot be parsed into profile text. | Prints the path/type/readability error; interactive mode offers retry and lets you enter a corrected path. |
| GitHub request or local file/database operation fails | Network/HTTP errors, inaccessible files, PDF-read errors, or SQLite errors can interrupt ingestion. | Prints the exception type and message, offers retry, and stops after `--ingestion-retries`. |
| Missing/unreadable/empty Job Description | Resume tailoring requires real JD text. | Stops with a clear message; provide `--jd`, `--jd-file`, or paste text interactively. |
| Gemini API failure or daily indexing quota reached | Invalid API access, provider errors, or the user's configured daily sync cap. | Shows the provider/quota error; if dirty items remain after quota exhaustion, resume generation is blocked until indexing can finish. |
| Empty user dossier | No profile items are available for the selected user. | Stops before tailoring; ingest a resume or GitHub profile first. |

Interactive ingestion retries default to three attempts. You may decline a retry at the prompt; in non-interactive mode the same input is retried up to the configured limit.
