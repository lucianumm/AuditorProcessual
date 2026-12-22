"""Check that public links in the user-facing documents answer (no 404 after a release)
and that the latest release carries the packages the documents tell people to download.

    python scripts/check_public_links.py [ARQUIVO.md ...]

Only http(s) links are requested, with HEAD (GET on refusal) and a short timeout; nothing
from the repository or any case is sent. Exit 1 lists the links that failed.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DOCS = ["README.md", "CHATGPT_UPLOAD.md", "docs/GUIA_USUARIO.md", "adapters/chatgpt/README.md",
                "adapters/claude/README.md", "adapters/gemini/README.md", "adapters/grok/README.md",
                "adapters/manus/README.md", "adapters/antigravity/README.md"]
REPOSITORY = "https://github.com/lucianumm/AuditorProcessual"
LATEST_RELEASE = "https://api.github.com/repos/lucianumm/AuditorProcessual/releases/latest"
REQUIRED_ASSETS = ("legal-process-parser.zip", "legal-process-parser-chatgpt.zip", "legal-process-parser-chatgpt.skill", "auditor-processual-claude.zip",
                   "auditor-processual-gemini-cli.zip", "auditor-processual-grok.zip", "auditor-processual-manus.zip", "auditor-processual-antigravity.zip", "SHA256SUMS.txt")
LINK_RE = re.compile(r"\]\((https?://[^)\s]+)\)|<(https?://[^>\s]+)>")


def status(url: str) -> int | str:
    for method in ("HEAD", "GET"):
        try:
            with urlopen(Request(url, method=method, headers={"User-Agent": "auditor-processual-link-check"}), timeout=20) as response:
                return response.status
        except HTTPError as error:
            if method == "HEAD" and error.code in {403, 405}:
                continue
            return error.code
        except (URLError, TimeoutError, OSError) as error:
            return type(error).__name__
    return "sem resposta"


def release_problems(release: dict) -> list[str]:
    """What is missing from the latest release, given the GitHub API answer."""
    names = {asset["name"] for asset in release.get("assets", [])}
    tag = release.get("tag_name", "?")
    missing = [name for name in REQUIRED_ASSETS if name not in names]
    if not any(name.endswith(".whl") for name in names):
        missing.append("wheel (.whl)")
    problems = [f"release {tag} sem {name}" for name in missing]
    if not (release.get("body") or "").strip():
        problems.append(f"release {tag} sem notas")
    return problems


def latest_release() -> list[str]:
    headers = {"User-Agent": "auditor-processual-link-check", "Accept": "application/vnd.github+json"}
    if os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    try:
        with urlopen(Request(LATEST_RELEASE, headers=headers), timeout=20) as response:
            return release_problems(json.load(response))
    except (URLError, TimeoutError, OSError, ValueError) as error:
        return [f"release mais recente não consultada: {error}"]


def main(argv: list[str]) -> int:
    docs = [Path(a) for a in argv] or [ROOT / d for d in DEFAULT_DOCS]
    urls = sorted({m.group(1) or m.group(2) for doc in docs if doc.is_file() for m in LINK_RE.finditer(doc.read_text(encoding="utf-8"))})
    failed, warnings = [], []
    for url in urls:
        code = status(url)
        if isinstance(code, int) and code < 400:
            continue
        # Installation links point to this repository; third-party sites (badges, social
        # profiles) may refuse automated clients and only produce a warning.
        (failed if url.startswith(REPOSITORY) else warnings).append(f"{code} {url}")
    if not argv:
        failed += latest_release()
    print(f"{len(urls)} links conferidos; {len(failed)} problemas no repositório; {len(warnings)} externos sem resposta")
    for line in failed:
        print("FALHA", line)
    for line in warnings:
        print("AVISO", line)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
