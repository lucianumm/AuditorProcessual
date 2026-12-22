"""Release checks that must not depend on memory: one version everywhere, notes taken from the CHANGELOG.

    python scripts/release_notes.py --version 1.2.0 --packages pacotes --notes notas.md

Fails when the version typed by the person who publishes is not the version of the code, or when the
CHANGELOG has no section for it; writes the notes and SHA256SUMS.txt for the packages.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIMIT = 120000  # GitHub refuses release notes above 125,000 characters


def code_version(root: Path = ROOT) -> str:
    match = re.search(r'^version = "([^"]+)"', (root / "pyproject.toml").read_text(encoding="utf-8"), re.M)
    if not match:
        raise ValueError("pyproject.toml sem versão")
    return match.group(1)


def notes(version: str, changelog: str) -> str:
    match = re.search(rf"^## {re.escape(version)} — .*?$(.*?)(?=^## |\Z)", changelog, re.M | re.S)
    if not match or not match.group(1).strip():
        raise ValueError(f"CHANGELOG sem seção para {version}")
    body = match.group(1).strip()
    return body if len(body) <= LIMIT else body[:LIMIT].rsplit("\n", 1)[0] + "\n\nTexto completo no CHANGELOG.md."


def checksums(folder: Path) -> str:
    files = sorted(p for p in folder.iterdir() if p.is_file() and p.name != "SHA256SUMS.txt")
    if not files:
        raise ValueError(f"Sem pacotes em {folder}")
    return "".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in files)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Confere a versão e prepara as notas e os hashes da release")
    parser.add_argument("--version", required=True)
    parser.add_argument("--packages", type=Path)
    parser.add_argument("--notes", type=Path)
    args = parser.parse_args(argv)
    try:
        wanted, current = args.version.strip().lstrip("v"), code_version()
        if wanted != current:
            raise ValueError(f"Versão pedida ({wanted}) diferente da versão do código ({current})")
        text = notes(wanted, (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
        if args.notes:
            args.notes.write_text(text + "\n", encoding="utf-8")
        if args.packages:
            (args.packages / "SHA256SUMS.txt").write_text(checksums(args.packages), encoding="utf-8")
    except (OSError, ValueError) as error:
        print(f"Release recusada: {error}", file=sys.stderr)
        return 1
    print(f"Versão {wanted} conferida")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
