# SiftCV

**SiftCV** is an AI-powered resume optimizer that builds tailored, 1-page, ATS-friendly resumes for specific companies and job descriptions from a student's complete master profile.

Instead of relying on generic prompt wrappers or fragile browser auto-apply bots, SiftCV aggregates verified projects, coding stats, and achievements into a structured Master Profile, clarifies missing metrics interactively, and compiles a strict 1-page resume.

---

## Project Architecture & Roadmap

- [x] **Module 1: 7-Stream Ingestion & SQLite Master Profile (`src/db.py`, `src/fetcher.py`, `src/manual_inputs.py`)**
- [x] **Module 2: Dirty-Flag AI Dossier Summarizer & LLM Provider (`src/llm_provider.py`, `src/prompts.py`, `src/indexer.py`)**
- [x] **Module 3: JD Deconstruction, Interactive Clarification & Resume JSON Tailor (`src/tailor.py`)**
- [x] **Module 4: Constrained 1-Page Typst PDF Renderer (`templates/resume.typ`, `src/renderer.py`)**
- [ ] **Phase 4.5 (Next): 90+ ATS Typst Template Upgrade & Prompt Fine-Tuning**
- [ ] **Module 5: Split-Screen Web UI (FastAPI + React)**

---

## Folder Structure

```text
SiftCV/
├── src/
│   ├── __init__.py
│   ├── db.py              # SQLite storage, dirty flags, sync logs, clarification persistence, and Master Dossier builder
│   ├── fetcher.py         # Automated fetchers (GitHub API, LeetCode GraphQL, Codeforces API, PDF parser)
│   ├── manual_inputs.py   # Structured manual entries (Hackathons, Certifications, Skills, Summary)
│   ├── llm_provider.py    # Centralized Gemini client, API key-pool rotation on 429, and structured output runner
│   ├── prompts.py         # All Pydantic schemas and prompt builders (M2 + M3)
│   ├── indexer.py         # Module 2 dirty-flag profile summarizer with daily sync quota enforcement
│   ├── tailor.py          # Module 3 two-pass JD clarification check and Resume JSON synthesizer
│   └── renderer.py        # Module 4 Typst PDF compiler with automatic 1-page overflow guard
├── templates/
│   └── resume.typ         # Single-column Typst resume template reading injected JSON
├── output/                # Generated 1-page PDFs (gitignored)
├── main.py                # End-to-end CLI pipeline runner
├── pyproject.toml         # Project dependencies managed via uv
├── .env                   # API keys (GEMINI_API_KEY / GEMINI_API_KEYS) — gitignored
├── .gitignore             # Ignores .venv, *.db, output/, and .env
└── README.md
Pipeline Overview (Modules 1–4)
Module 1 — 7-Stream Ingestion: Pulls repositories (github), competitive programming stats (cp), uploaded baseline resumes (resume), and structured manual entries (hackathon, cert, skills, summary) into siftcv.db.

Module 2 — Dirty-Flag Dossier Summarizer: Processes only unindexed rows (is_indexed = 0) into dense 120–250 word engineering dossiers using gemini-3.5-flash-lite, capped at 1–2 syncs per day. Assembles the full Master Dossier in Python with zero token overhead.

Module 3 — Two-Pass JD Tailor (gemini-3.8-flash):

Pass 1 (ClarificationPlan): Extracts target role and JD signals, then asks up to 3 targeted questions if top-matching projects lack metrics—saving user answers permanently back into SQLite.

Pass 2 (TailoredResume): Synthesizes a strictly grounded, character-budgeted JSON resume aligned to the target JD.

Module 4 — 1-Page Typst Renderer: Compiles TailoredResume JSON via typst and verifies page count via pypdf, automatically stepping through layout density presets and deterministic bullet trimming so every PDF fits cleanly on 1 page.

Local Setup & Execution
Prerequisites
Python 3.11+

uv package manager

A Google AI Studio API key (GEMINI_API_KEY or comma-separated GEMINI_API_KEYS in .env)

Installation & Running
Bash
# Install dependencies
uv add httpx pypdf google-genai pydantic python-dotenv typst

# Configure your Gemini API key
echo 'GEMINI_API_KEY="your_api_key_here"' > .env

# Run the end-to-end pipeline (Index -> Clarify -> Tailor -> Render 1-Page PDF)
uv run main.py