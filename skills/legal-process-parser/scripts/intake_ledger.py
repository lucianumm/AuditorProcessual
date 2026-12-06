"""Intake ledger: every upload attempt leaves a trace, accepted or refused.

A refused file (unsupported format, password, size limit, invalid content) is
preserved in original/ and listed in recebimento.json/.md, so the evidence
coverage matrix keeps it as a pending item instead of letting it vanish. The
ledger also keeps every name and relative path received for the same bytes.
"""
from __future__ import annotations

import argparse
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from .case_memory import atomic_json, atomic_text, identity
except ImportError:
    from case_memory import atomic_json, atomic_text, identity

LEDGER = "recebimento.json"
STATUSES = {"aceito", "duplicado", "recusado", "sistema"}
# Operating-system residue, listed in the ledger but not treated as evidence.
SYSTEM_NAMES = {".ds_store", "thumbs.db", "desktop.ini", ".localized"}
SYSTEM_DIRS = {"__macosx"}


def is_system_file(label: str) -> bool:
    parts = [part.lower() for part in label.replace("\\", "/").split("/")]
    return bool(parts) and (parts[-1] in SYSTEM_NAMES or parts[-1].startswith("._") or any(p in SYSTEM_DIRS for p in parts))


def _sha256(path: Path) -> str:
    import hashlib
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def load_ledger(output: Path) -> dict[str, Any]:
    path = output / LEDGER
    if not path.is_file():
        return {"schema_version": "1.0", "entries": []}
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
        raise ValueError(f"{LEDGER} inválido: lista entries obrigatória")
    return data


def categorize(error: BaseException) -> str:
    text = str(error)
    if "PROTECTED_PDF" in text or "criptografado" in text or type(error).__name__ == "FileNotDecryptedError":
        return "protegido_por_senha"
    if "não suportado" in text:
        return "formato_nao_suportado"
    if "limite" in text or "excede" in text:
        return "limite_excedido"
    if "não contém" in text or "inválid" in text or "binário" in text:
        return "arquivo_invalido"
    return "erro_de_processamento"


def record(output: Path, source: Path, *, status: str, label: str | None = None, reason: str | None = None,
           category: str | None = None, parent: str | None = None, digest: str | None = None) -> dict[str, Any]:
    """Append one intake event; identical events are recorded once."""
    if status not in STATUSES:
        raise ValueError(f"status deve ser um de {sorted(STATUSES)}")
    output.mkdir(parents=True, exist_ok=True)
    digest = digest or _sha256(source)
    entry = {"sha256": digest, "name": source.name, "label": (label or source.name).replace("\\", "/"),
             "size_bytes": source.stat().st_size, "status": status, "category": category,
             "reason": (reason or "")[:500] or None, "parent_sha256": parent}
    entry["id"] = identity({k: v for k, v in entry.items()})[:16]
    ledger = load_ledger(output)
    if not any(item.get("id") == entry["id"] for item in ledger["entries"]):
        entry["recorded_at"] = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        ledger["entries"].append(entry)
        atomic_json(output / LEDGER, ledger)
        atomic_text(output / "recebimento.md", ledger_markdown(ledger))
    return entry


def record_entry(output: Path, *, item_id: str, label: str, size_bytes: int, reason: str, category: str,
                 parent: str | None = None) -> dict[str, Any]:
    """Refused entry whose bytes could not be extracted (password, unsafe path, size); it stays pending."""
    output.mkdir(parents=True, exist_ok=True)
    entry = {"sha256": item_id, "name": label.rsplit("/", 1)[-1], "label": label, "size_bytes": int(size_bytes),
             "status": "recusado", "category": category, "reason": reason[:500], "parent_sha256": parent}
    entry["id"] = identity(entry)[:16]
    ledger = load_ledger(output)
    if not any(item.get("id") == entry["id"] for item in ledger["entries"]):
        entry["recorded_at"] = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        ledger["entries"].append(entry)
        atomic_json(output / LEDGER, ledger)
        atomic_text(output / "recebimento.md", ledger_markdown(ledger))
    return entry


def preserve_refused(output: Path, source: Path, digest: str) -> Path:
    """Keep the refused bytes next to the accepted originals; nothing is deleted or rewritten."""
    target = output / "original" / f"{digest[:16]}-{source.name}"
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        shutil.copy2(source, target)
    return target


def refused_items(ledger: dict[str, Any], accepted: set[str]) -> list[dict[str, Any]]:
    """Latest refusal per item whose bytes never entered the corpus.

    A refusal is superseded when the same bytes, or the same label in a later run (an
    entry retried after a size or time limit), were accepted afterwards.
    """
    latest: dict[str, dict[str, Any]] = {}
    accepted_labels: dict[str, int] = {}
    for position, entry in enumerate(ledger.get("entries", [])):
        if entry.get("status") in {"aceito", "duplicado"}:
            accepted_labels[entry["label"]] = position
    for position, entry in enumerate(ledger.get("entries", [])):
        if entry.get("status") != "recusado" or entry.get("sha256") in accepted:
            continue
        if accepted_labels.get(entry["label"], -1) > position:
            continue
        latest[entry["sha256"]] = entry
    return list(latest.values())


def labels_by_sha(ledger: dict[str, Any]) -> dict[str, list[str]]:
    labels: dict[str, list[str]] = {}
    for entry in ledger.get("entries", []):
        if entry.get("status") in {"aceito", "duplicado"}:
            names = labels.setdefault(entry["sha256"], [])
            if entry["label"] not in names:
                names.append(entry["label"])
    return labels


def summary(ledger: dict[str, Any]) -> dict[str, Any]:
    latest: dict[str, dict[str, Any]] = {}
    for entry in ledger.get("entries", []):
        latest[(entry["sha256"], entry["label"])] = entry
    rows = list(latest.values())
    accepted_shas = {r["sha256"] for r in rows if r["status"] in {"aceito", "duplicado"}}
    refused = [r for r in rows if r["status"] == "recusado" and r["sha256"] not in accepted_shas]
    return {"received": len(rows), "accepted": sum(r["status"] == "aceito" for r in rows),
            "duplicates": sum(r["status"] == "duplicado" for r in rows), "refused": len(refused),
            "system_files": sum(r["status"] == "sistema" for r in rows),
            "refused_items": [{"label": r["label"], "category": r["category"], "reason": r["reason"]} for r in refused]}


def unaccounted(uploaded: dict[str, str], memory: dict[str, Any], ledger: dict[str, Any]) -> list[str]:
    """Labels of uploads (label -> SHA-256) found neither in the corpus nor in the ledger."""
    known = {doc["sha256"] for doc in memory.get("documents", [])}
    known |= {entry["sha256"] for entry in ledger.get("entries", [])}
    return sorted(label for label, digest in uploaded.items() if digest not in known)


def ledger_markdown(ledger: dict[str, Any]) -> str:
    totals = summary(ledger)
    lines = ["# RECEBIMENTO DOS ARQUIVOS", "",
             f"**Recebidos: {totals['received']} · aceitos: {totals['accepted']} · duplicados: {totals['duplicates']} · "
             f"recusados: {totals['refused']} · arquivos de sistema: {totals['system_files']}**", "",
             "> Todo arquivo enviado aparece aqui. Recusado não é descartado: o original fica preservado e o item "
             "segue pendente na matriz de cobertura até ser convertido, reenviado ou examinado de outra forma.", "",
             "| Arquivo | SHA-256 | Tamanho | Situação | Motivo |", "|---|---|---|---|---|"]
    for entry in ledger.get("entries", []):
        reason = (entry.get("reason") or "—").replace("|", "\\|").replace("\n", " ")
        status = entry["status"] + (f" ({entry['category']})" if entry.get("category") else "")
        lines.append(f"| {entry['label'].replace('|', '/')} | `{entry['sha256'][:16]}` | {entry['size_bytes']} | {status} | {reason} |")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Mostra o livro de recebimento de um caso.")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(summary(load_ledger(args.output)), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
