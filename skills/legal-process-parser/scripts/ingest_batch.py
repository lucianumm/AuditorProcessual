"""Batch intake: a folder or package with many files, nothing silently dropped.

    python scripts/ingest_batch.py PASTA_OU_PACOTE.zip --output saida --task audit

Every file is ingested on its own (one bad file never stops the batch) and recorded in
recebimento.json. ZIP entries (also nested ZIPs) and e-mail attachments are extracted
with per-entry limits and ingested with their relative path; legacy Office files are
converted locally with LibreOffice when available and linked as the same document;
RAR/7z packages are extracted with bsdtar/7z when available. The case-wide state
(memory, reports, coverage matrix, bundle) is rebuilt once at the end. Nothing is sent
to third parties and nothing inside the files is executed.
"""
from __future__ import annotations

import argparse
import email
import email.policy
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
import unicodedata
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

try:
    from .case_lock import case_lock
    from .case_memory import identity
    from .document_formats import LEGACY_OLE_FORMATS, OTHER_ARCHIVE_FORMATS
    from .ingest_document import finalize_corpus, run_ingest
    from .intake_ledger import is_system_file, record as record_intake, record_entry, summary as ledger_summary, load_ledger
    from .path_policy import ancestor_reason, sensitive_reason
except ImportError:
    from case_lock import case_lock
    from case_memory import identity
    from document_formats import LEGACY_OLE_FORMATS, OTHER_ARCHIVE_FORMATS
    from ingest_document import finalize_corpus, run_ingest
    from intake_ledger import is_system_file, record as record_intake, record_entry, summary as ledger_summary, load_ledger
    from path_policy import ancestor_reason, sensitive_reason

MAX_ENTRY_BYTES = 4 * 1024 ** 3          # one entry; larger ones stay pending, never truncated
MAX_ARCHIVE_BYTES = 64 * 1024 ** 3       # all expansions of one batch together
MAX_RATIO = 1000                         # expansion ratio above this on a large entry is treated as a ZIP bomb
MAX_ENTRIES = 20000                      # members extracted in one batch, all packages together
MIN_FREE_BYTES = 256 * 1024 ** 2         # never fill the disk while expanding


@dataclass
class BatchBudget:
    """One budget for the whole batch: nested packages cannot reset it."""
    max_bytes: int = MAX_ARCHIVE_BYTES
    max_members: int = MAX_ENTRIES
    max_entry_bytes: int = MAX_ENTRY_BYTES
    max_depth: int = 3
    max_seconds: float | None = None
    min_free_bytes: int = MIN_FREE_BYTES
    used_bytes: int = 0
    used_members: int = 0
    started: float = field(default_factory=time.monotonic)

    def expired(self) -> bool:
        return self.max_seconds is not None and time.monotonic() - self.started > self.max_seconds

    def refusal(self, size: int, dest: Path) -> str | None:
        if self.used_members + 1 > self.max_members:
            return f"limite de {self.max_members} membros extraídos no lote"
        if size > self.max_entry_bytes:
            return "entrada acima do limite seguro por arquivo"
        if self.used_bytes + size > self.max_bytes:
            return "lote acima do limite total de bytes expandidos"
        probe = dest if dest.exists() else next((p for p in dest.parents if p.exists()), dest)
        if shutil.disk_usage(probe).free - size < self.min_free_bytes:
            return "espaço livre insuficiente no disco"
        return None

    def spend(self, size: int) -> None:
        self.used_bytes += size
        self.used_members += 1


def _entry_key(name: str) -> str:
    """Names that collide on any common filesystem (Unicode form, case, separators, "./" and "//")."""
    parts = [part for part in PurePosixPath(name.replace("\\", "/")).parts if part != "/"]
    return unicodedata.normalize("NFC", "/".join(parts)).casefold()
CONVERTIBLE = {".doc", ".xls", ".ppt"}
TOOL_TIMEOUT = 900


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_relative(name: str) -> PurePosixPath | None:
    clean = name.replace("\\", "/")
    path = PurePosixPath(clean)
    if clean.startswith("/") or ":" in clean.split("/")[0] or ".." in path.parts or not path.parts:
        return None
    return path


def expand_zip(archive_path: Path, dest: Path, parent_label: str, parent_sha: str, output: Path,
               budget: BatchBudget | None = None) -> list[tuple[Path, str]]:
    """Extract every entry to its own destination; refused entries are recorded, never skipped silently.

    Entries whose names collide (repeated, or equal after Unicode normalization or case
    folding) each go to an exclusive folder named by their position in the package and keep
    that position in the label: two different contents never share one temporary file.
    """
    budget = budget or BatchBudget()
    extracted: list[tuple[Path, str]] = []
    with zipfile.ZipFile(archive_path) as archive:
        infos = [info for info in archive.infolist() if not info.is_dir()]
        keys: dict[str, int] = {}
        for info in infos:
            keys[_entry_key(info.filename)] = keys.get(_entry_key(info.filename), 0) + 1
        for position, info in enumerate(infos, 1):
            colliding = keys[_entry_key(info.filename)] > 1
            label = f"{parent_label}/{info.filename}" + (f" (entrada {position} do pacote; nome repetido)" if colliding else "")
            pseudo = identity(parent_sha, info.filename, position)

            def refuse(reason: str, category: str) -> None:
                record_entry(output, item_id=pseudo, label=label, size_bytes=info.file_size, reason=reason,
                             category=category, parent=parent_sha)

            relative = _safe_relative(info.filename)
            if relative is None:
                refuse("Caminho inseguro no pacote (absoluto ou com '..'); entrada não extraída.", "arquivo_invalido")
                continue
            if ((info.external_attr >> 16) & 0o170000) == 0o120000:
                refuse("Link simbólico no pacote; não seguido.", "arquivo_invalido")
                continue
            if info.flag_bits & 1:
                refuse("Entrada protegida por senha; pedir cópia acessível.", "protegido_por_senha")
                continue
            over = budget.refusal(info.file_size, dest)
            if over:
                refuse(f"Entrada não extraída: {over}; enviar separadamente ou retomar com mais espaço.", "limite_excedido")
                continue
            if info.file_size > 64 * 1024 ** 2 and info.compress_size and info.file_size / info.compress_size > MAX_RATIO:
                refuse("Razão de compressão anormal (possível bomba de compressão); entrada não extraída.", "limite_excedido")
                continue
            base = dest / f"__entrada_{position:05d}" if colliding else dest
            target = base.joinpath(*relative.parts)
            if target.exists():
                refuse("Destino temporário já ocupado; entrada não extraída para não misturar conteúdos.", "arquivo_invalido")
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            written = 0
            with archive.open(info) as stream, target.open("xb") as handle:
                while chunk := stream.read(1024 * 1024):
                    written += len(chunk)
                    if written > info.file_size or written > budget.max_entry_bytes:
                        break
                    handle.write(chunk)
            if written != info.file_size:
                target.unlink(missing_ok=True)
                refuse("Tamanho real difere do declarado no pacote; entrada não extraída.", "arquivo_invalido")
                continue
            budget.spend(written)
            extracted.append((target, label))
    return extracted


def extract_attachments(eml_path: Path, dest: Path, parent_label: str, output: Path | None = None,
                        parent_sha: str | None = None, budget: BatchBudget | None = None) -> list[tuple[Path, str]]:
    """Every attachment to its own file; repeated names keep their position; the batch budget applies."""
    budget = budget or BatchBudget()
    message = email.message_from_bytes(eml_path.read_bytes(), policy=email.policy.default)
    parts = []
    for index, part in enumerate(message.walk(), 1):
        if part.is_multipart():
            continue
        filename = part.get_filename()
        if not (part.is_attachment() or filename):
            continue
        name = Path((filename or f"anexo-{index}.bin").replace("\\", "/")).name or f"anexo-{index}.bin"
        parts.append((index, name, part))
    keys: dict[str, int] = {}
    for _, name, _ in parts:
        keys[_entry_key(name)] = keys.get(_entry_key(name), 0) + 1
    extracted = []
    for position, (index, name, part) in enumerate(parts, 1):
        payload = part.get_payload(decode=True) or b""
        label = f"{parent_label}/{name}" + (f" (anexo {position}; nome repetido)" if keys[_entry_key(name)] > 1 else "")
        over = budget.refusal(len(payload), dest)
        if over:
            if output is not None:
                record_entry(output, item_id=identity(parent_sha or parent_label, name, position), label=label,
                             size_bytes=len(payload), reason=f"Anexo não extraído: {over}.", category="limite_excedido",
                             parent=parent_sha)
            continue
        target = dest / f"{index:03d}-{name}"
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as handle:
            handle.write(payload)
        budget.spend(len(payload))
        extracted.append((target, label))
    return extracted


def convert_with_libreoffice(source: Path, dest: Path) -> Path | None:
    binary = shutil.which("soffice") or shutil.which("libreoffice")
    if not binary:
        return None
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as profile:
        # Private profile, headless, no macros executed (LibreOffice default security).
        args = [binary, f"-env:UserInstallation=file://{Path(profile).as_posix()}", "--headless", "--norestore",
                "--convert-to", "pdf", "--outdir", str(dest), str(source)]
        try:
            subprocess.run(args, capture_output=True, timeout=TOOL_TIMEOUT, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return None
    converted = dest / (source.stem + ".pdf")
    return converted if converted.is_file() and converted.stat().st_size > 0 else None


def extract_other_archive(source: Path, dest: Path, parent_label: str) -> list[tuple[Path, str]] | None:
    """RAR/7z via bsdtar or 7z when installed; links and paths outside the folder are removed."""
    dest.mkdir(parents=True, exist_ok=True)
    if shutil.which("bsdtar"):
        args = [shutil.which("bsdtar"), "-xf", str(source), "-C", str(dest)]
    elif shutil.which("7z") or shutil.which("7za"):
        args = [shutil.which("7z") or shutil.which("7za"), "x", "-y", f"-o{dest}", str(source)]
    else:
        return None
    try:
        result = subprocess.run(args, capture_output=True, timeout=TOOL_TIMEOUT, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    root = dest.resolve()
    extracted = []
    for path in sorted(dest.rglob("*")):
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            path.unlink(missing_ok=True)
            continue
        if path.is_file():
            extracted.append((path, f"{parent_label}/{path.relative_to(dest).as_posix()}"))
    return extracted


def _inventory(input_path: Path) -> list[tuple[Path, str]]:
    """Files to ingest; a sensitive folder is listed once (to be refused) and never entered."""
    if input_path.is_file():
        return [(input_path, input_path.name)]
    items = []
    for current, dirs, files in os.walk(input_path, followlinks=False):
        here = Path(current)
        for name in sorted(dirs):
            folder = here / name
            if folder.is_symlink() or sensitive_reason(folder):
                items.append((folder, folder.relative_to(input_path).as_posix()))
        dirs[:] = sorted(d for d in dirs if not (here / d).is_symlink() and not sensitive_reason(here / d))
        for name in sorted(files):
            path = here / name
            items.append((path, path.relative_to(input_path).as_posix()))
    return sorted(items, key=lambda item: item[1])


def _already_ingested(output: Path) -> set[tuple[str, str]]:
    """(SHA-256, label) pairs a previous run of this batch already accepted: resuming never re-ingests them."""
    try:
        entries = load_ledger(output)["entries"]
    except (OSError, ValueError):
        return set()
    return {(e["sha256"], e["label"]) for e in entries if e.get("status") in {"aceito", "duplicado"}}


def ingest_batch(input_path: Path, output: Path, *, task: str = "ingest", max_depth: int = 3,
                 convert: bool = True, budget: BatchBudget | None = None,
                 path_guard: Any = None) -> dict[str, Any]:
    """Ingest a folder or package; `path_guard(path)` may refuse a descendant before it is read."""
    budget = budget or BatchBudget(max_depth=max_depth)
    max_depth = budget.max_depth
    input_path, output = input_path.resolve(), output.resolve()
    if not input_path.exists():
        raise FileNotFoundError(f"Entrada não encontrada: {input_path}")
    if input_path.is_dir() and output.is_relative_to(input_path):
        raise ValueError("A pasta de saída não pode ficar dentro da pasta recebida")
    refused_root = sensitive_reason(input_path) or (ancestor_reason(input_path) if input_path.is_dir() else None)
    if refused_root:
        raise ValueError(refused_root)
    # Without an explicit guard (CLI use), sensitive descendants are still refused before reading.
    path_guard = path_guard or sensitive_reason
    with case_lock(output, "ingestão em lote"):
        return _ingest_inventory(input_path, output, task=task, max_depth=max_depth, convert=convert, budget=budget, path_guard=path_guard)


def _ingest_inventory(input_path: Path, output: Path, *, task: str, max_depth: int, convert: bool, budget: BatchBudget,
                      path_guard: Any) -> dict[str, Any]:
    staging = output / ".staging"
    queue: list[tuple[Path, str, str | None, int]] = [(p, label, None, 0) for p, label in _inventory(input_path)]
    relations: list[dict[str, str]] = []
    results: list[dict[str, Any]] = []
    done_before = _already_ingested(output)
    expanded: set[str] = set()
    try:
        while queue:
            path, label, parent, depth = queue.pop(0)
            if budget.expired():
                # Not dropped: recorded with its real hash, so a new run resumes exactly here.
                for pending_path, pending_label, pending_parent, _ in [(path, label, parent, depth), *queue]:
                    if pending_path.is_file() and not pending_path.is_symlink():
                        record_intake(output, pending_path, status="recusado", label=pending_label, parent=pending_parent,
                                      category="limite_excedido",
                                      reason="Lote interrompido pelo limite de tempo; executar novamente para retomar.")
                        results.append({"label": pending_label, "status": "pendente", "reason": "limite de tempo"})
                queue.clear()
                break
            refusal = path_guard(path) if path_guard else None
            if refusal:
                record_entry(output, item_id=identity("guard", label), label=label, size_bytes=0, reason=refusal,
                             category="arquivo_invalido", parent=parent)
                results.append({"label": label, "status": "recusado", "reason": refusal})
                continue
            if path.is_symlink():
                record_entry(output, item_id=identity("symlink", label), label=label, size_bytes=0,
                             reason="Link simbólico na pasta recebida; não seguido.", category="arquivo_invalido", parent=parent)
                results.append({"label": label, "status": "recusado", "reason": "link simbólico"})
                continue
            if is_system_file(label):
                record_intake(output, path, status="sistema", label=label, parent=parent)
                results.append({"label": label, "status": "sistema"})
                continue
            digest = _sha256(path)
            if (digest, label) in done_before:
                results.append({"label": label, "status": "retomado", "sha256": digest})
            else:
                try:
                    result = run_ingest(path, output, task=task, defer_corpus=True, source_label=label, parent_sha256=parent)
                    results.append({"label": label, "status": result.get("intake", {}).get("duplicate_of") and "duplicado" or "aceito",
                                    "sha256": digest})
                except Exception as error:  # recorded by run_ingest; the batch goes on
                    results.append({"label": label, "status": "recusado", "reason": f"{type(error).__name__}: {str(error)[:200]}"})
                    if path.suffix.lower() != ".zip":
                        continue
            suffix = path.suffix.lower()
            work = staging / f"{digest[:16]}-{len(expanded):05d}"
            container = suffix == ".zip" or suffix == ".eml" or suffix in OTHER_ARCHIVE_FORMATS
            if container and digest in expanded:
                continue  # the same package twice: its members were already queued once
            if container and depth >= max_depth:
                record_entry(output, item_id=identity("depth", digest), label=label + " (conteúdo interno)", size_bytes=path.stat().st_size,
                             reason=f"Profundidade máxima de pacotes/anexos ({max_depth}) atingida; enviar o conteúdo separadamente.",
                             category="limite_excedido", parent=parent)
                continue
            if container:
                expanded.add(digest)
            if suffix == ".zip" and zipfile.is_zipfile(path):
                try:
                    queue.extend((p, lab, digest, depth + 1) for p, lab in expand_zip(path, work, label, digest, output, budget))
                except (ValueError, zipfile.BadZipFile, OSError) as error:
                    record_entry(output, item_id=identity("expand", digest), label=label + " (expansão)", size_bytes=path.stat().st_size,
                                 reason=f"Pacote não expandido: {error}", category="limite_excedido", parent=parent)
            elif suffix == ".eml":
                queue.extend((p, lab, digest, depth + 1)
                             for p, lab in extract_attachments(path, work, label, output, digest, budget))
            elif suffix in OTHER_ARCHIVE_FORMATS:
                extracted = extract_other_archive(path, work, label)
                if extracted:
                    queue.extend((p, lab, digest, depth + 1) for p, lab in extracted)
            elif convert and suffix in CONVERTIBLE and suffix in LEGACY_OLE_FORMATS:
                converted = convert_with_libreoffice(path, work)
                if converted:
                    pdf_label = f"{label} (convertido para PDF)"
                    try:
                        run_ingest(converted, output, task=task, defer_corpus=True, source_label=pdf_label, parent_sha256=digest)
                        relations.append({"older": digest, "newer": _sha256(converted)})
                        results.append({"label": pdf_label, "status": "aceito", "converted_from": label})
                    except Exception as error:
                        results.append({"label": pdf_label, "status": "recusado", "reason": str(error)[:200]})
    finally:
        finalize_corpus(output, bundle=not relations)
        # Extracted copies are preserved in original/ by each ingestion; the work area is not evidence.
        shutil.rmtree(staging, ignore_errors=True)
    if relations:
        try:
            from .document_relations import record_relation
        except ImportError:
            from document_relations import record_relation
        for relation in relations:
            if relation["older"] != relation["newer"]:
                record_relation(output, older=relation["older"], newer=relation["newer"], relation="same_document_version",
                                reason="Conversão local para PDF (LibreOffice, sem execução de macros)", recorded_by="ingest_batch.py")
        finalize_corpus(output)
    totals = ledger_summary(load_ledger(output))
    matrix = json.loads((output / "matriz_cobertura_probatoria.json").read_text(encoding="utf-8"))
    return {"input": str(input_path), "received": totals, "results": results,
            "evidence_coverage": {"status": matrix["status"], "line": matrix["reconference_line"],
                                  "omissions_beyond_reading": sum(row["status"] == "pendente_omissao" and not row.get("awaiting_reading_only")
                                                                  for row in matrix["items"])},
            "files": ["recebimento.md", "matriz_cobertura_probatoria.md"]}


def main() -> int:
    parser = argparse.ArgumentParser(description="Ingere pasta ou pacote inteiro, registrando cada arquivo (aceito, duplicado ou recusado).")
    parser.add_argument("input", type=Path, help="Pasta, ZIP, e-mail ou arquivo único")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--task", default="ingest", choices=("ingest", "analyze", "petition", "deadlines", "evidence", "audit"))
    parser.add_argument("--max-depth", type=int, default=3, help="Profundidade de pacotes dentro de pacotes")
    parser.add_argument("--no-convert", action="store_true", help="Não converter .doc/.xls/.ppt com LibreOffice")
    parser.add_argument("--max-seconds", type=float, help="Limite de tempo; o restante fica registrado para retomada")
    parser.add_argument("--max-gb", type=float, help="Limite total de bytes expandidos no lote (GB)")
    args = parser.parse_args()
    budget = BatchBudget(max_depth=args.max_depth, max_seconds=args.max_seconds,
                         max_bytes=int(args.max_gb * 1024 ** 3) if args.max_gb else MAX_ARCHIVE_BYTES)
    try:
        report = ingest_batch(args.input, args.output, task=args.task, convert=not args.no_convert, budget=budget)
    except (OSError, ValueError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False))
        return 2
    print(json.dumps({k: v for k, v in report.items() if k != "results"}, ensure_ascii=False, indent=2))
    # Right after intake everything is still unread; the exit code reports what intake itself left behind.
    return 3 if report["evidence_coverage"]["omissions_beyond_reading"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
