import base64
import httpx
from src.db import upsert_item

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


def fetch_github(username: str, token: str | None = None, max_repos: int = 15) -> int:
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
                source="github",
                title=name,
                raw_content=raw_content,
                metadata={
                    "url": repo["html_url"],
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
            source="skills",
            title="GitHub Detected Languages",
            raw_content=", ".join(sorted(detected_languages)),
            metadata={"languages": sorted(detected_languages)},
            fetch_method="api",
        )

    return saved_count