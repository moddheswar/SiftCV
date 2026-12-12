import base64
import httpx
from src.core.db import upsert_item
from pathlib import Path
from pypdf import PdfReader

GITHUB_API = "https://api.github.com"
MANIFEST_FILES = {"pyproject.toml", "requirements.txt", "package.json", "Cargo.toml", "pom.xml"}


def _decode_github_file(client: httpx.Client, url: str, limit: int = 2500) -> str:
    resp = client.get(url)
    if resp.status_code != 200:
        return ""
    encoded = resp.json().get("content", "")
    if not encoded:
        return ""
    return base64.b64decode(encoded).decode("utf-8", errors="ignore").strip()[:limit]


def fetch_github(user_id: int, username: str, token: str | None = None, max_repos: int = 15) -> int:
    """Fetches GitHub repos with description, README, languages, root files, and manifest."""
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    saved_count = 0
    detected_languages: set[str] = set()

    with httpx.Client(headers=headers, timeout=15.0) as client:
        resp = client.get(
            f"{GITHUB_API}/users/{username}/repos",
            params={"sort": "updated", "per_page": max_repos, "type": "owner"},
        )
        resp.raise_for_status()
        repos = resp.json()

        for repo in repos:
            if repo.get("fork"):
                continue

            name = repo["name"]
            description = (repo.get("description") or "").strip()
            topics = repo.get("topics", [])

            # 1. Full language breakdown
            lang_resp = client.get(f"{GITHUB_API}/repos/{username}/{name}/languages")
            repo_langs = list(lang_resp.json().keys()) if lang_resp.status_code == 200 else []
            detected_languages.update(repo_langs)

            # 2. Root file tree + dependency manifest
            root_files: list[str] = []
            manifest_snippet = ""
            contents_resp = client.get(f"{GITHUB_API}/repos/{username}/{name}/contents")
            if contents_resp.status_code == 200 and isinstance(contents_resp.json(), list):
                for entry in contents_resp.json():
                    fname = entry["name"]
                    root_files.append(f"{fname}/" if entry["type"] == "dir" else fname)
                    if fname in MANIFEST_FILES and not manifest_snippet:
                        raw_manifest = _decode_github_file(client, entry["url"], limit=1000)
                        if raw_manifest:
                            manifest_snippet = f"--- {fname} ---\n{raw_manifest}"

            # 3. Full README.md (up to 3,000 chars)
            readme_text = _decode_github_file(
                client, f"{GITHUB_API}/repos/{username}/{name}/readme", limit=3000
            )

            # Combined rich text for vector search + LLM tailoring
            raw_content = (
                f"Project: {name}\n"
                f"Description: {description or 'None'}\n"
                f"Languages: {', '.join(repo_langs) or 'Unknown'}\n"
                f"Topics: {', '.join(topics) or 'None'}\n"
                f"Root Files: {', '.join(root_files[:20])}\n\n"
                f"{manifest_snippet}\n\n"
                f"README:\n{readme_text or 'No README found'}"
            ).strip()

            upsert_item(
                user_id=user_id,
                source="github",
                title=name,
                raw_content=raw_content,
                metadata={
                    "url": repo["html_url"],
                    "github_username": username,
                    "description": description,
                    "has_readme": bool(readme_text),
                    "readme_preview": readme_text[:200],
                    "languages": repo_langs,
                    "topics": topics,
                    "root_files": root_files[:20],
                    "stars": repo.get("stargazers_count", 0),
                    "updated_at": repo.get("pushed_at"),
                },
                fetch_method="api",
            )
            saved_count += 1

    if detected_languages:
        upsert_item(
            user_id=user_id,
            source="skills",
            title="GitHub Detected Languages",
            raw_content=", ".join(sorted(detected_languages)),
            metadata={"languages": sorted(detected_languages)},
            fetch_method="api",
        )

    return saved_count
def fetch_codeforces(user_id: int, handle: str) -> dict:
    """Fetches Codeforces rating, rank, and unique solved problem count."""
    with httpx.Client(timeout=15.0) as client:
        info_resp = client.get(
            "https://codeforces.com/api/user.info", params={"handles": handle}
        )
        info_resp.raise_for_status()
        user = info_resp.json()["result"][0]

        status_resp = client.get(
            "https://codeforces.com/api/user.status", params={"handle": handle}
        )
        status_resp.raise_for_status()
        submissions = status_resp.json()["result"]

    unique_solved = {
        (sub["problem"].get("contestId"), sub["problem"].get("index"))
        for sub in submissions
        if sub.get("verdict") == "OK"
    }

    rating = user.get("rating", 0)
    max_rating = user.get("maxRating", 0)
    rank = user.get("rank", "Unrated").title()
    solved_count = len(unique_solved)

    summary = (
        f"Codeforces ({handle}): {solved_count} problems solved | "
        f"Rating: {rating} (Max: {max_rating}, {rank})"
    )
    metadata = {
        "platform": "Codeforces",
        "handle": handle,
        "solved": solved_count,
        "rating": rating,
        "max_rating": max_rating,
        "rank": rank,
        "url": f"https://codeforces.com/profile/{handle}",
    }

    upsert_item(
        user_id=user_id,
        source="cp",
        title="Codeforces Profile",
        raw_content=summary,
        metadata=metadata,
        fetch_method="api",
    )
    return metadata


def fetch_leetcode(user_id: int, username: str) -> dict:
    """Fetches LeetCode solved counts (Easy/Medium/Hard) and contest rating via GraphQL."""
    query = """
    query getUserProfile($username: String!) {
      matchedUser(username: $username) {
        username
        submitStatsGlobal {
          acSubmissionNum {
            difficulty
            count
          }
        }
      }
      userContestRanking(username: $username) {
        rating
        topPercentage
      }
    }
    """
    with httpx.Client(timeout=15.0) as client:
        resp = client.post(
            "https://leetcode.com/graphql/",
            json={"query": query, "variables": {"username": username}},
            headers={"Content-Type": "application/json", "Referer": "https://leetcode.com"},
        )
        resp.raise_for_status()
        data = resp.json().get("data", {})

    matched = data.get("matchedUser")
    if not matched:
        raise ValueError(f"LeetCode user '{username}' not found")

    counts = {
        row["difficulty"]: row["count"]
        for row in matched["submitStatsGlobal"]["acSubmissionNum"]
    }
    contest = data.get("userContestRanking") or {}
    rating = round(contest.get("rating", 0))
    top_pct = contest.get("topPercentage")

    total_solved = counts.get("All", 0)
    easy = counts.get("Easy", 0)
    medium = counts.get("Medium", 0)
    hard = counts.get("Hard", 0)

    rating_str = f" | Contest Rating: {rating} (Top {top_pct}%)" if rating else ""
    summary = (
        f"LeetCode ({username}): {total_solved} problems solved "
        f"(Easy: {easy}, Medium: {medium}, Hard: {hard}){rating_str}"
    )
    metadata = {
        "platform": "LeetCode",
        "handle": username,
        "solved": total_solved,
        "easy": easy,
        "medium": medium,
        "hard": hard,
        "rating": rating,
        "top_percentage": top_pct,
        "url": f"https://leetcode.com/u/{username}/",
    }

    upsert_item(
        user_id=user_id,
        source="cp",
        title="LeetCode Profile",
        raw_content=summary,
        metadata=metadata,
        fetch_method="api",
    )
    return metadata


def save_manual_cp(
    user_id: int,
    platform: str,
    handle: str,
    solved: int,
    rating: int | None = None,
    highlight: str = "",
) -> dict:
    """Manual fallback for any CP platform (AtCoder, HackerRank, CodeChef, or offline backup)."""
    rating_part = f" | Rating: {rating}" if rating else ""
    extra_part = f" | {highlight}" if highlight else ""
    summary = f"{platform} ({handle}): {solved} problems solved{rating_part}{extra_part}"

    metadata = {
        "platform": platform,
        "handle": handle,
        "solved": solved,
        "rating": rating,
        "highlight": highlight,
    }
    upsert_item(
        user_id=user_id,
        source="cp",
        title=f"{platform} Profile",
        raw_content=summary,
        metadata=metadata,
        fetch_method="manual",
    )
    return metadata
def ingest_resume_pdf(user_id: int, pdf_path: str | Path, label: str = "Baseline Resume") -> dict:
    """Extracts clean text and embedded links from an existing PDF resume."""
    path = Path(pdf_path)
    if not path.exists():
        raise FileNotFoundError(f"Resume PDF not found at: {path}")

    reader = PdfReader(path)
    pages_text: list[str] = []
    extracted_links: set[str] = set()

    for page in reader.pages:
        text = page.extract_text() or ""
        if text.strip():
            pages_text.append(text.strip())

        # Also pull clickable hyperlinks embedded in the PDF annotations
        if "/Annots" in page:
            for annot in page["/Annots"]:
                obj = annot.get_object()
                uri = obj.get("/A", {}).get("/URI")
                if uri:
                    extracted_links.add(str(uri))

    full_text = "\n\n".join(pages_text).strip()
    if not full_text:
        raise ValueError("PDF has no selectable text (it may be a scanned image). Use manual paste fallback.")

    metadata = {
        "file_name": path.name,
        "file_path": str(path.resolve()),
        "page_count": len(reader.pages),
        "char_count": len(full_text),
        "embedded_links": sorted(extracted_links),
    }

    upsert_item(
        user_id=user_id,
        source="resume",
        title=label,
        raw_content=full_text,
        metadata=metadata,
        fetch_method="pdf_parse",
    )
    return metadata


def save_manual_resume(
    user_id: int,
    raw_text: str,
    label: str = "Baseline Resume",
    file_path: str | Path | None = None,
) -> dict:
    """Manual fallback when the user pastes raw resume text instead of uploading a PDF."""
    cleaned = raw_text.strip()
    metadata = {
        "file_name": Path(file_path).name if file_path else None,
        "file_path": str(Path(file_path).resolve()) if file_path else None,
        "page_count": 1,
        "char_count": len(cleaned),
        "embedded_links": [],
    }
    upsert_item(
        user_id=user_id,
        source="resume",
        title=label,
        raw_content=cleaned,
        metadata=metadata,
        fetch_method="manual",
    )
    return metadata