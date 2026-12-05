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
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

try:
    from .case_memory import identity
    from .document_formats import LEGACY_OLE_FORMATS, OTHER_ARCHIVE_FORMATS
    from .ingest_document import finalize_corpus, run_ingest
    from .intake_ledger import is_system_file, record as record_intake, record_entry, summary as ledger_summary, load_ledger
except ImportError:
    from case_memory import identity
    from document_formats import LEGACY_OLE_FORMATS, OTHER_ARCHIVE_FORMATS
    from ingest_document import finalize_corpus, run_ingest
    from intake_ledger import is_system_file, record as record_intake, record_entry, summary as ledger_summary, load_ledger

MAX_ENTRY_BYTES = 4 * 1024 ** 3          # one entry; larger ones stay pending, never truncated
MAX_ARCHIVE_BYTES = 64 * 1024 ** 3       # whole expansion of one package
MAX_RATIO = 1000                         # expansion ratio above this on a large entry is treated as a ZIP bomb
MAX_ENTRIES = 20000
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


def expand_zip(archive_path: Path, dest: Path, parent_label: str, parent_sha: str, output: Path) -> list[tuple[Path, str]]:
    """Extract every entry with per-entry limits; refused entries are recorded, never skipped silently."""
    extracted: list[tuple[Path, str]] = []
    total = 0
    with zipfile.ZipFile(archive_path) as archive:
        infos = [info for info in archive.infolist() if not info.is_dir()]
        if len(infos) > MAX_ENTRIES:
            raise ValueError(f"Pacote com {len(infos)} entradas excede o limite de {MAX_ENTRIES}; dividir o envio")
        for info in infos:
            label = f"{parent_label}/{info.filename}"
            pseudo = identity(parent_sha, info.filename)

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
            if info.file_size > MAX_ENTRY_BYTES or total + info.file_size > MAX_ARCHIVE_BYTES:
                refuse("Entrada acima do limite seguro de expansão; enviar separadamente.", "limite_excedido")
                continue
            if info.file_size > 64 * 1024 ** 2 and info.compress_size and info.file_size / info.compress_size > MAX_RATIO:
                refuse("Razão de compressão anormal (possível bomba de compressão); entrada não extraída.", "limite_excedido")
                continue
            target = dest.joinpath(*relative.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            written = 0
            with archive.open(info) as stream, target.open("wb") as handle:
                while chunk := stream.read(1024 * 1024):
                    written += len(chunk)
                    if written > info.file_size or written > MAX_ENTRY_BYTES:
                        break
                    handle.write(chunk)
            if written != info.file_size:
                target.unlink(missing_ok=True)
                refuse("Tamanho real difere do declarado no pacote; entrada não extraída.", "arquivo_invalido")
                continue
            total += written
            extracted.append((target, label))
    return extracted


def extract_attachments(eml_path: Path, dest: Path, parent_label: str) -> list[tuple[Path, str]]:
    message = email.message_from_bytes(eml_path.read_bytes(), policy=email.policy.default)
    extracted = []
    for index, part in enumerate(message.walk(), 1):
        if part.is_multipart():
            continue
        filename = part.get_filename()
        if not (part.is_attachment() or filename):
            continue
        payload = part.get_payload(decode=True) or b""
        name = Path((filename or f"anexo-{index}.bin").replace("\\", "/")).name or f"anexo-{index}.bin"
        target = dest / f"{index:03d}-{name}"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)
        extracted.append((target, f"{parent_label}/{name}"))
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
    if input_path.is_file():
        return [(input_path, input_path.name)]
    items = []
    for path in sorted(input_path.rglob("*")):
        label = path.relative_to(input_path).as_posix()
        if path.is_symlink():
            items.append((path, label))  # recorded below as refused, never followed
        elif path.is_file():
            items.append((path, label))
    return items


def ingest_batch(input_path: Path, output: Path, *, task: str = "ingest", max_depth: int = 3,
                 convert: bool = True) -> dict[str, Any]:
    input_path, output = input_path.resolve(), output.resolve()
    if not input_path.exists():
        raise FileNotFoundError(f"Entrada não encontrada: {input_path}")
    if input_path.is_dir() and output.is_relative_to(input_path):
        raise ValueError("A pasta de saída não pode ficar dentro da pasta recebida")
    staging = output / ".staging"
    queue: list[tuple[Path, str, str | None, int]] = [(p, label, None, 0) for p, label in _inventory(input_path)]
    relations: list[dict[str, str]] = []
    results: list[dict[str, Any]] = []
    try:
        while queue:
            path, label, parent, depth = queue.pop(0)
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
            try:
                result = run_ingest(path, output, task=task, defer_corpus=True, source_label=label, parent_sha256=parent)
                results.append({"label": label, "status": result.get("intake", {}).get("duplicate_of") and "duplicado" or "aceito",
                                "sha256": digest})
            except Exception as error:  # recorded by run_ingest; the batch goes on
                results.append({"label": label, "status": "recusado", "reason": f"{type(error).__name__}: {str(error)[:200]}"})
                if path.suffix.lower() != ".zip":
                    continue
            suffix = path.suffix.lower()
            work = staging / digest[:16]
            if suffix == ".zip" and depth < max_depth and zipfile.is_zipfile(path):
                try:
                    queue.extend((p, lab, digest, depth + 1) for p, lab in expand_zip(path, work, label, digest, output))
                except (ValueError, zipfile.BadZipFile, OSError) as error:
                    record_entry(output, item_id=identity("expand", digest), label=label + " (expansão)", size_bytes=path.stat().st_size,
                                 reason=f"Pacote não expandido: {error}", category="limite_excedido", parent=parent)
            elif suffix == ".eml":
                queue.extend((p, lab, digest, depth + 1) for p, lab in extract_attachments(path, work, label))
            elif suffix in OTHER_ARCHIVE_FORMATS and depth < max_depth:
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
            "evidence_coverage": {"status": matrix["status"], "line": matrix["reconference_line"]},
            "files": ["recebimento.md", "matriz_cobertura_probatoria.md"]}


def main() -> int:
    parser = argparse.ArgumentParser(description="Ingere pasta ou pacote inteiro, registrando cada arquivo (aceito, duplicado ou recusado).")
    parser.add_argument("input", type=Path, help="Pasta, ZIP, e-mail ou arquivo único")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--task", default="ingest", choices=("ingest", "analyze", "petition", "deadlines", "evidence", "audit"))
    parser.add_argument("--max-depth", type=int, default=3, help="Profundidade de pacotes dentro de pacotes")
    parser.add_argument("--no-convert", action="store_true", help="Não converter .doc/.xls/.ppt com LibreOffice")
    args = parser.parse_args()
    try:
        report = ingest_batch(args.input, args.output, task=args.task, max_depth=args.max_depth, convert=not args.no_convert)
    except (OSError, ValueError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False))
        return 2
    print(json.dumps({k: v for k, v in report.items() if k != "results"}, ensure_ascii=False, indent=2))
    return 0 if report["evidence_coverage"]["status"] != "omission" else 3


if __name__ == "__main__":
    raise SystemExit(main())
