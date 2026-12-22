"""Which paths a session may read or write: authorized roots plus a sensitive-path denylist.

Used by the MCP server for every path argument (including paths inside JSON payloads)
and by ingest_batch.py for every descendant of a folder or package, so a protection
that holds for one file cannot be bypassed by passing its parent folder.

Authorized roots come from AUDITOR_PROCESSUAL_ROOTS (paths separated by os.pathsep);
without it, the working directory and the system temporary folder. Comparison is by
resolved path components (symlinks followed), never by substring.
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

ROOTS_ENV = "AUDITOR_PROCESSUAL_ROOTS"
SENSITIVE_DIRS = {".ssh", ".gnupg", ".aws", ".azure", ".kube", ".docker", ".password-store",
                  "keychains", ".local/share/keyrings", ".config/gcloud", ".config/gh"}
# Files, not folders: an assistant's upload folder (e.g. ~/.claude/uploads) must stay usable.
SENSITIVE_FILES = {".netrc", ".pgpass", ".git-credentials", "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519",
                   ".npmrc", ".pypirc", "credentials.json", ".credentials.json"}
SYSTEM_PREFIXES = ("/etc", "/proc", "/sys", "/dev", "/boot", "/root/.ssh", "/var/run", "/run")
WINDOWS_SYSTEM = {"windows", "system32", "programdata"}


def allowed_roots() -> list[Path]:
    raw = os.environ.get(ROOTS_ENV, "")
    roots = [Path(item).expanduser().resolve() for item in raw.split(os.pathsep) if item.strip()]
    if not roots:
        roots = [Path.cwd().resolve(), Path(tempfile.gettempdir()).resolve()]
    return roots


def _components(path: Path) -> list[str]:
    return [part.casefold() for part in path.parts]


def sensitive_reason(path: Path) -> str | None:
    """Reason to refuse a path that is (or lies inside) a credential/system location."""
    resolved = path.resolve()
    posix = resolved.as_posix()
    if any(posix == prefix or posix.startswith(prefix + "/") for prefix in SYSTEM_PREFIXES):
        return "Acesso a diretório sensível do sistema bloqueado"
    parts = _components(resolved)
    joined = "/".join(parts)
    for name in SENSITIVE_DIRS:
        if "/" in name:
            if f"/{name}/" in f"/{joined}/":
                return f"Caminho sensível bloqueado ({name})"
        elif name in parts:
            return f"Caminho sensível bloqueado ({name})"
    if parts and parts[-1] in SENSITIVE_FILES:
        return f"Arquivo de credenciais bloqueado ({parts[-1]})"
    if os.name == "nt" and len(parts) > 1 and parts[1] in WINDOWS_SYSTEM:
        return "Acesso a diretório do sistema bloqueado"
    return None


def ancestor_reason(path: Path) -> str | None:
    """A folder that contains the home directory (or the filesystem root) is never walked whole."""
    resolved = path.resolve()
    home = Path.home().resolve()
    if resolved == Path(resolved.anchor) or resolved == home or home.is_relative_to(resolved):
        return "Pasta ancestral da pasta pessoal ou raiz do sistema: indicar a pasta do caso"
    return None


def outside_roots_reason(path: Path, roots: list[Path] | None = None) -> str | None:
    resolved = path.resolve()
    roots = roots if roots is not None else allowed_roots()
    if any(resolved == root or resolved.is_relative_to(root) for root in roots):
        return None
    return (f"Caminho fora das raízes autorizadas desta sessão; incluir a pasta do caso em {ROOTS_ENV} "
            "(caminhos separados por os.pathsep)")


def refusal(path: Path, *, roots: list[Path] | None = None, walk: bool = False, confine: bool = True) -> str | None:
    """First reason to refuse `path`, or None. `walk` marks a folder whose descendants will be read."""
    reason = sensitive_reason(path)
    if reason:
        return reason
    if walk and path.is_dir():
        reason = ancestor_reason(path)
        if reason:
            return reason
    if confine:
        return outside_roots_reason(path, roots)
    return None


def descendant_guard(roots: list[Path] | None = None, confine: bool = True):
    """Callable for ingest_batch.py: refuses a descendant before its bytes are read or copied."""
    def guard(path: Path) -> str | None:
        return refusal(path, roots=roots, confine=confine)
    return guard
