```markdown
# SiftCV

**SiftCV** is an AI-powered resume optimizer that builds tailored, 1-page, ATS-friendly resumes for specific companies and job descriptions from a student's complete master profile.

Instead of relying on generic prompt wrappers or fragile browser auto-apply bots, SiftCV aggregates verified projects, coding stats, and achievements into a structured Master Profile, retrieves only the highest-signal items for a target Job Description (JD), and compiles a clean 1-page resume.

---

## Project Architecture & Roadmap

- [x] **Module 1: 7-Stream Ingestion & SQLite Master Profile (`src/db.py`, `src/fetcher.py`, `src/manual_inputs.py`)**
- [ ] **Module 2: Dirty-Flag AI Summarizer & Vector Indexer (`src/indexer.py`)**
- [ ] **Module 3: JD Deconstruction & Hybrid Retrieval (`src/matcher.py`)**
- [ ] **Module 4: Constrained Resume Synthesis & 1-Page Typst Renderer (`src/synthesizer.py`, `src/renderer.py`)**
- [ ] **Module 5: Split-Screen Web UI (FastAPI + React)**

---

## Module 1: Data Ingestion & Storage Layer

Module 1 collects raw profile data from **7 distinct sources**, normalizes them into a single unified SQLite schema (`siftcv.db`), and separates automated external fetching from manual user inputs.

### Folder Structure

```text
SiftCV/
├── src/
│   ├── __init__.py
│   ├── db.py              # SQLite connection, STRICT schema initialization, and upserts
│   ├── fetcher.py         # Automated fetchers (GitHub API, LeetCode GraphQL, Codeforces API, PDF parser)
│   └── manual_inputs.py   # Structured manual entries (Hackathons, Certifications, Skills, Summary)
├── main.py                # CLI runner and verification script
├── pyproject.toml         # Project dependencies managed via uv
├── .gitignore             # Ignores .venv, *.db, *.sqlite3, and .env
└── README.md

```

### The 7 Input Streams

| # | Stream (`source`) | Handler Module | Method | Data Captured |
| --- | --- | --- | --- | --- |
| **1** | `resume` | `src/fetcher.py` | `pypdf` PDF parser + manual text fallback | Full selectable text and embedded hyperlink annotations (`/URI`) |
| **2** | `github` | `src/fetcher.py` | GitHub REST API | Original repos (non-fork), descriptions, full language breakdown, root file trees, manifest snippets (`pyproject.toml`, `package.json`, etc.), and `README.md` |
| **3** | `cp` | `src/fetcher.py` | Codeforces REST API & LeetCode GraphQL | Unique solved problem counts, Easy/Medium/Hard split, ratings, and ranks |
| **4** | `hackathon` | `src/manual_inputs.py` | Manual structured input | Event name, project built, rank/outcome, tech stack, and year |
| **5** | `cert` | `src/manual_inputs.py` | Manual structured input | Certification title, issuing organization, issue date, and Credly/verification URL |
| **6** | `skills` | `src/fetcher.py` & `src/manual_inputs.py` | Auto-aggregated + manual | Programming languages auto-detected from GitHub plus categorized manual skills (frameworks, DB/cloud, tools) |
| **7** | `summary` | `src/manual_inputs.py` | Manual structured input | Career objective, target roles, education line, and header contact links |

### Database Schema (`profile_items`)

All 7 streams are stored in a single `STRICT` SQLite table with a composite uniqueness constraint `UNIQUE(source, title)` so re-syncing updates existing rows cleanly via `ON CONFLICT ... DO UPDATE`.

```sql
CREATE TABLE IF NOT EXISTS profile_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    title TEXT NOT NULL,
    raw_content TEXT,
    metadata_json TEXT NOT NULL,
    fetch_method TEXT NOT NULL,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(source, title)
) STRICT;

```

---

## Local Setup & Running Module 1

### Prerequisites

* Python 3.11+
* [`uv`](https://docs.astral.sh/uv/) package manager

### Installation & Execution

```bash
# Install dependencies
uv add httpx pypdf

# Run the Module 1 sync and verify stored rows in siftcv.db
uv run main.py

```

```

```