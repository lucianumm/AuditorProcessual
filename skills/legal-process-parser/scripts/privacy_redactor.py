"""LGPD & judicial secrecy reversible pseudonymizer and CNJ Res. 332/2020 & 615/2025 AI Governance audit builder.

Pure Python standard library implementation. The rehydration vault never leaves the
machine: it lives in a per-user store outside the case folder (AUDITOR_PROCESSUAL_VAULT_DIR,
default ~/.auditor_processual/vaults), is created with owner-only permissions and is
referred to by an opaque `vault_ref`. Tool outputs, logs and the sanitized export carry
masked text and counts only; rehydration writes a local file and returns no text.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


# Candidates in any common layout; a match is masked when fully formatted, labelled
# nearby ("CPF", "CNPJ") or when its check digits are valid (see _document_sub).
CNPJ_RE = re.compile(r"(?<![\d./-])\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}(?![\d/-]|\.\d)")
CPF_RE = re.compile(r"(?<![\d./-])\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?![\d/-]|\.\d)")
LABEL_WINDOW = 24
VAULT_DIR_ENV = "AUDITOR_PROCESSUAL_VAULT_DIR"
COVERED_CATEGORIES = ["PARTE (nomes informados)", "CPF", "CNPJ", "EMAIL", "OAB", "CONTA", "TELEFONE", "CEP"]
NOT_COVERED = ["nomes não informados", "endereços sem CEP", "RG e outros documentos", "datas de nascimento",
               "dados de saúde e outros dados sensíveis descritos em texto livre"]
EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
OAB_RE = re.compile(
    r"\bOAB\s*(?:/\s*[A-Z]{2}|-[A-Z]{2}|\s+[A-Z]{2})\s*(?:n[ºo°.]?\s*)?\d{1,3}(?:\.?\d{3})*(?:-[A-Za-z0-9])?\b",
    re.I,
)
BANK_ACCOUNT_RE = re.compile(
    r"\b(?:ag[êe]ncia|ag\.?)\s*:?\s*\d{3,5}(?:-[0-9Xx])?\s*(?:[,;/\s-]+)?"
    r"(?:conta(?:\s+corrente|\s+poupan[çc]a)?|c/?c|c/?p)\s*:?\s*\d{3,12}(?:-[0-9Xx])?\b",
    re.I,
)
PHONE_RE = re.compile(
    r"(?<!\d)(?:\+55\s*)?(?:\(\d{2}\)\s*|\b\d{2}\s+)9?\d{4}[-\s]\d{4}\b"
)
CEP_RE = re.compile(
    r"(?<!\d)(?:CEP\s*:?\s*)?(?:\d{2}\.\d{3}-\d{3}|\b\d{5}-\d{3})\b(?!\.)"
)
TOKEN_RE = re.compile(r"\[([A-Z_]+_\d{3,})\]")


def _now_utc() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _cpf_valid(digits: str) -> bool:
    if len(digits) != 11 or len(set(digits)) == 1:
        return False
    for size in (9, 10):
        total = sum(int(d) * w for d, w in zip(digits[:size], range(size + 1, 1, -1)))
        if (total * 10 % 11) % 10 != int(digits[size]):
            return False
    return True


def _cnpj_valid(digits: str) -> bool:
    if len(digits) != 14 or len(set(digits)) == 1:
        return False
    for size, weights in ((12, [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]), (13, [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])):
        rest = sum(int(d) * w for d, w in zip(digits[:size], weights)) % 11
        if (0 if rest < 2 else 11 - rest) != int(digits[size]):
            return False
    return True


def _document_sub(category: str, text: str, state: dict[str, Any]) -> str:
    regex, validator, formatted = ((CNPJ_RE, _cnpj_valid, lambda v: "/" in v and "-" in v) if category == "CNPJ"
                                   else (CPF_RE, _cpf_valid, lambda v: v.count(".") == 2 and "-" in v))

    def decide(match: re.Match[str]) -> str:
        value = match.group(0)
        before = text[max(0, match.start() - LABEL_WINDOW):match.start()]
        labelled = re.search(rf"\b{category}\b", before, re.I) is not None
        if formatted(value) or labelled or validator(re.sub(r"\D", "", value)):
            return _assign_token(category, value, state)
        return value
    return regex.sub(decide, text)


def _init_vault(vault: dict[str, Any] | None) -> dict[str, Any]:
    if vault is None:
        return {
            "schema_version": "1.0",
            "created_at": _now_utc(),
            "tokens_to_values": {},
            "values_to_tokens": {},
            "counts": {},
        }
    return {
        "schema_version": str(vault.get("schema_version", "1.0")),
        "created_at": str(vault.get("created_at") or _now_utc()),
        "tokens_to_values": dict(vault.get("tokens_to_values", {})),
        "values_to_tokens": dict(vault.get("values_to_tokens", {})),
        "counts": dict(vault.get("counts", {})),
    }


def _assign_token(category: str, original: str, state: dict[str, Any]) -> str:
    lookup_key = f"{category}::{original}"
    existing = state["values_to_tokens"].get(lookup_key)
    if existing:
        return existing
    next_index = int(state["counts"].get(category, 0)) + 1
    token = f"[{category}_{next_index:03d}]"
    while token in state["tokens_to_values"]:
        next_index += 1
        token = f"[{category}_{next_index:03d}]"
    state["counts"][category] = next_index
    state["tokens_to_values"][token] = original
    state["values_to_tokens"][lookup_key] = token
    return token


def pseudonymize_text(
    text: str,
    vault: dict[str, Any] | None = None,
    custom_names: list[str] | None = None,
) -> tuple[str, dict[str, Any]]:
    """Mask Brazilian PII and custom party names into deterministic reversible tokens."""
    state = _init_vault(vault)
    result = text or ""

    if custom_names:
        cleaned_names = sorted(
            {name.strip() for name in custom_names if isinstance(name, str) and name.strip()},
            key=len,
            reverse=True,
        )
        for name in cleaned_names:
            pattern = re.compile(r"(?<!\w)" + re.escape(name) + r"(?!\w)", re.I)
            result = pattern.sub(lambda m: _assign_token("PARTE", m.group(0), state), result)

    result = _document_sub("CNPJ", result, state)
    result = _document_sub("CPF", result, state)
    rules: list[tuple[str, re.Pattern[str]]] = [
        ("EMAIL", EMAIL_RE),
        ("OAB", OAB_RE),
        ("CONTA", BANK_ACCOUNT_RE),
        ("TELEFONE", PHONE_RE),
        ("CEP", CEP_RE),
    ]
    for category, regex in rules:
        result = regex.sub(lambda m, cat=category: _assign_token(cat, m.group(0), state), result)

    state["updated_at"] = _now_utc()
    return result, state


def rehydrate_text(text: str, vault: dict[str, Any]) -> str:
    """Restore exact original PII values locally from a pseudonymization vault."""
    if not text or not vault:
        return text or ""
    mapping = vault.get("tokens_to_values") if isinstance(vault.get("tokens_to_values"), dict) else vault
    return TOKEN_RE.sub(lambda m: str(mapping.get(m.group(0), m.group(0))), text)


RESIDUAL_PATTERNS = (
    ("número com 11 ou 14 dígitos", re.compile(r"(?<!\d)(?:\d[.\s/-]?){10}\d(?:(?:[.\s/-]?\d){3})?(?!\d)")),
    ("e-mail", EMAIL_RE),
    ("documento rotulado", re.compile(r"\b(?:CPF|CNPJ|RG|CNH|PIS|NIT|CTPS)\b\s*(?:n[ºo°.]?\s*)?[:\-]?\s*[\dX][\dX.\-/\s]{5,}", re.I)),
    ("telefone", PHONE_RE),
)


CNJ_NUMBER_RE = re.compile(r"\b\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}\b")


def residual_check(text: str) -> list[dict[str, str]]:
    """What still looks like personal data after masking; a sanitized output must return [].

    The CNJ case number (NNNNNNN-DD.AAAA.J.TR.OOOO) is public procedural data and is ignored.
    """
    findings = []
    text = CNJ_NUMBER_RE.sub(" ", text or "")
    for label, regex in RESIDUAL_PATTERNS:
        for match in regex.finditer(text):
            if TOKEN_RE.fullmatch(match.group(0).strip()):
                continue
            findings.append({"kind": label, "excerpt": "…" + match.group(0)[:4] + "•••"})
    return findings


def vault_store(create: bool = True) -> Path:
    raw = os.environ.get(VAULT_DIR_ENV)
    if raw:
        base = Path(raw).expanduser()
    elif os.name == "nt" and os.environ.get("LOCALAPPDATA"):
        base = Path(os.environ["LOCALAPPDATA"]) / "AuditorProcessual" / "vaults"
    else:
        base = Path.home() / ".auditor_processual" / "vaults"
    if not create:
        return base.resolve()
    base.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(base, 0o700)
    except OSError:
        pass
    return base.resolve()


def write_private_json(path: Path, data: Any) -> Path:
    """Owner-only from creation (0600 on POSIX; per-user profile folder on Windows)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + f".{uuid.uuid4().hex[:8]}.tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    os.replace(temporary, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return path


def save_vault(vault: dict[str, Any], vault_ref: str | None = None, path: Path | None = None) -> tuple[str, Path]:
    vault_ref = vault_ref or vault.get("vault_ref") or "vault-" + uuid.uuid4().hex[:16]
    if not re.fullmatch(r"vault-[0-9a-f]{16}", vault_ref):
        raise ValueError("vault_ref inválido")
    vault = dict(vault, vault_ref=vault_ref)
    target = path or (vault_store() / f"{vault_ref}.json")
    write_private_json(target, vault)
    return vault_ref, target


def load_vault(vault_ref: str | None = None, path: Path | None = None) -> dict[str, Any]:
    if path is None:
        if not vault_ref or not re.fullmatch(r"vault-[0-9a-f]{16}", vault_ref):
            raise ValueError("Informe vault_ref válido (vault-<16 hex>) ou o caminho local do cofre")
        path = vault_store() / f"{vault_ref}.json"
    if not path.is_file():
        raise FileNotFoundError("Cofre não encontrado neste computador")
    return json.loads(path.read_text(encoding="utf-8-sig"))


def is_vault_file(path: Path) -> bool:
    name = path.name.lower()
    return name == "privacy_vault.json" or name.endswith(".vault.json") or re.fullmatch(r"vault-[0-9a-f]{16}\.json", name) is not None


def _load_json_safe(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def build_cnj615_audit_record(
    case_dir: Path,
    model_info: str = "unspecified",
    human_reviewer: str | None = None,
) -> dict[str, Any]:
    """Generate an AI governance & supervision audit record per CNJ Res. 332/2020 & 615/2025."""
    case_dir = case_dir.resolve()
    manifest = _load_json_safe(case_dir / "manifest.json")
    quality_gate = _load_json_safe(case_dir / "quality_gate.json")
    recovery = _load_json_safe(case_dir / "recovery_findings.json")
    memory = _load_json_safe(case_dir / "case_memory.json")
    # Counts only: the vault itself lives outside the case folder (privacy_summary.json);
    # a legacy privacy_vault.json inside the case is read for its counts, never copied.
    vault = _load_json_safe(case_dir / "privacy_summary.json") or _load_json_safe(case_dir / "privacy_vault.json")

    preserved_sources: list[dict[str, Any]] = []
    source_meta = manifest.get("source")
    if isinstance(source_meta, dict) and source_meta.get("sha256"):
        preserved_sources.append({
            "name": source_meta.get("name"),
            "sha256": source_meta.get("sha256"),
            "pages": source_meta.get("pages"),
            "preserved_path": source_meta.get("preserved_path"),
        })
    for doc in memory.get("documents", []) if isinstance(memory.get("documents"), list) else []:
        if isinstance(doc, dict) and doc.get("sha256") and not any(s.get("sha256") == doc.get("sha256") for s in preserved_sources):
            preserved_sources.append({
                "name": doc.get("name"),
                "sha256": doc.get("sha256"),
                "pages": len(doc.get("pages", [])) if isinstance(doc.get("pages"), list) else None,
                "folder": doc.get("folder"),
            })

    unexecuted_checks: list[str] = [
        "Verificação criptográfica de cadeias ICP-Brasil (.p7s) não executada localmente.",
        "Vigência material, direito intertemporal e subsunção normativa exigem validação jurídica humana.",
    ]
    coverage = manifest.get("coverage", {}) if isinstance(manifest.get("coverage"), dict) else {}
    if coverage.get("semantic_vision_unavailable", 0):
        unexecuted_checks.append("Visão semântica multimodal pendente em uma ou mais páginas/segmentos.")
    if not manifest.get("ocr_requested", False):
        unexecuted_checks.append("OCR local não foi solicitado na execução atual.")
    for warning in manifest.get("warnings", []) if isinstance(manifest.get("warnings"), list) else []:
        if isinstance(warning, str) and warning not in unexecuted_checks:
            unexecuted_checks.append(warning)

    reviewer_clean = human_reviewer.strip() if isinstance(human_reviewer, str) and human_reviewer.strip() else None
    vault_present = bool(vault.get("tokens_to_values") or vault.get("vault_ref"))
    confidentiality = str(manifest.get("confidentiality", "normal"))

    return {
        "schema_version": "1.0",
        "generated_at": _now_utc(),
        "normative_framework": [
            "Resolução CNJ nº 332/2020 (Ética, transparência e governança em IA no Poder Judiciário)",
            "Resolução CNJ nº 615/2025 (Governança, auditabilidade e supervisão humana de IA)",
            "Lei nº 13.709/2018 (LGPD — Proteção de Dados Pessoais)",
        ],
        "case_directory": str(case_dir),
        "process_id": manifest.get("process_id", "Não identificado nos autos"),
        "ai_system": {
            "engine_version": manifest.get("engine_version", "unknown"),
            "execution_fingerprint": manifest.get("execution_fingerprint"),
            "model_info": model_info or "unspecified",
            "task": manifest.get("task", "unspecified"),
            "autonomous_decision_making": False,
        },
        "human_supervision": {
            "required": True,
            "human_reviewer": reviewer_clean,
            "supervision_status": "reviewer_assigned" if reviewer_clean else "pending_human_review",
            "ready_for_unreviewed_filing": False,
        },
        "preserved_sources": preserved_sources,
        "artifact_hashes_count": len(manifest.get("artifact_hashes", {})) if isinstance(manifest.get("artifact_hashes"), dict) else 0,
        "privacy_governance": {
            "confidentiality_level": confidentiality,
            "pseudonymization_mode": "vault_active" if vault_present else "not_applied",
            "redacted_counts": vault.get("counts", {}) if vault_present else {},
            "judicial_secrecy_alert": confidentiality == "restricted",
        },
        "unexecuted_local_checks": unexecuted_checks,
        "quality_gate": {
            "status": quality_gate.get("status", manifest.get("quality_gate", {}).get("status", "review_required")),
            "blocking_gates": quality_gate.get("blocking_gates", manifest.get("quality_gate", {}).get("blocking_gates", [])),
            "recovery_status": recovery.get("status", manifest.get("recovery", {}).get("status", "unknown")),
        },
        "mandatory_lawyer_review_notice": (
            "AVISO OBRIGATÓRIO (Resolução CNJ nº 332/2020 e Resolução CNJ nº 615/2025): "
            "Os artefatos gerados constituem apoio técnico-documental automatizado sob estrita "
            "supervisão humana. É vedado o protocolo ou uso decisório sem conferência integral "
            "dos autos originais, das citações normativas/jurisprudenciais em fonte oficial e "
            "validação por advogado(a) ou profissional juridicamente habilitado(a)."
        ),
    }


def redact_file(source: Path, output: Path, *, names: list[str] | None = None, vault_ref: str | None = None,
                vault_path: Path | None = None, case_dir: Path | None = None) -> dict[str, Any]:
    """Mask a local file; the vault goes to the private store and only counts are returned."""
    existing = None
    if vault_path is not None and vault_path.is_file():
        existing = load_vault(path=vault_path)
    elif vault_ref:
        existing = load_vault(vault_ref)
    redacted, vault = pseudonymize_text(source.read_text(encoding="utf-8-sig"), vault=existing, custom_names=names)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(redacted, encoding="utf-8")
    ref, stored = save_vault(vault, vault_ref or (existing or {}).get("vault_ref"), vault_path)
    residual = residual_check(redacted)
    summary = {"schema_version": "1.0", "vault_ref": ref, "counts": vault["counts"], "updated_at": _now_utc(),
               "covered_categories": COVERED_CATEGORIES, "not_covered": NOT_COVERED, "residual_findings": len(residual)}
    if case_dir is not None:
        (case_dir / "privacy_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"status": "redacted", "output": str(output), "vault_ref": ref, "vault_location": "armazenamento local privado",
            "vault_inside_case": bool(case_dir and stored.resolve().is_relative_to(case_dir.resolve())),
            "counts": vault["counts"], "residual_findings": residual, "covered_categories": COVERED_CATEGORIES,
            "not_covered": NOT_COVERED, "input_sha256": _sha256_file(source)}


def rehydrate_file(source: Path, output: Path, *, vault_ref: str | None = None, vault_path: Path | None = None) -> dict[str, Any]:
    """Explicit local operation: writes the restored file and returns no text."""
    vault = load_vault(vault_ref, vault_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    restored = rehydrate_text(source.read_text(encoding="utf-8-sig"), vault)
    output.write_text(restored, encoding="utf-8")
    try:
        os.chmod(output, 0o600)
    except OSError:
        pass
    return {"status": "rehydrated_locally", "output": str(output)}


def sanitized_export(files: list[Path], destination: Path, *, case_dir: Path | None = None) -> dict[str, Any]:
    """Allowlisted, masked files only; any residual finding or vault-like content refuses the export."""
    problems: dict[str, list] = {}
    entries = []
    for path in files:
        text = path.read_text(encoding="utf-8-sig")
        if is_vault_file(path) or '"tokens_to_values"' in text or '"values_to_tokens"' in text:
            problems[path.name] = [{"kind": "cofre ou mapeamento reversível", "excerpt": "—"}]
            continue
        residual = residual_check(text)
        if residual:
            problems[path.name] = residual
        entries.append((path, hashlib.sha256(text.encode("utf-8")).hexdigest()))
    if problems:
        return {"status": "refused", "sanitized": False, "pending_review": problems,
                "meaning": "Pendências de revisão impedem classificar a saída como sanitizada."}
    summary = _load_json_safe(case_dir / "privacy_summary.json") if case_dir else {}
    manifest = {"schema_version": "1.0", "generated_at": _now_utc(), "sanitized": True,
                "files": [{"name": path.name, "sha256": digest} for path, digest in entries],
                "counts": summary.get("counts", {}), "covered_categories": COVERED_CATEGORIES, "not_covered": NOT_COVERED,
                "notice": "Exportação sanitizada por controles técnicos; não certifica conformidade legal. "
                          "Nomes e dados não cobertos dependem de revisão humana."}
    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for path, _ in entries:
            archive.write(path, path.name)
        archive.writestr("exportacao_sanitizada.json", json.dumps(manifest, ensure_ascii=False, indent=2))
    return {"status": "exported", "sanitized": True, "output": str(destination), "files": len(entries)}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Pseudonimização reversível (LGPD) e registro de auditoria CNJ Res. 332/2020 & 615/2025."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    redact_cmd = sub.add_parser("redact", help="Pseudonimiza PII em arquivo de texto com cofre local reversível.")
    redact_cmd.add_argument("input", type=Path, help="Arquivo de entrada (UTF-8)")
    redact_cmd.add_argument("--output", type=Path, required=True, help="Arquivo pseudonimizado de saída")
    redact_cmd.add_argument("--vault", type=Path, help="Caminho explícito do cofre (padrão: armazenamento privado fora do caso)")
    redact_cmd.add_argument("--vault-ref", help="Reusar o cofre vault-<16 hex> do armazenamento privado")
    redact_cmd.add_argument("--case-dir", type=Path, help="Pasta do caso: grava privacy_summary.json (só contagens)")
    redact_cmd.add_argument("--name", action="append", default=[], dest="names", help="Nome próprio adicional a mascarar")

    rehydrate_cmd = sub.add_parser("rehydrate", help="Restaura valores originais localmente usando o cofre.")
    rehydrate_cmd.add_argument("input", type=Path, help="Arquivo pseudonimizado")
    rehydrate_cmd.add_argument("--vault", type=Path, help="Caminho do cofre")
    rehydrate_cmd.add_argument("--vault-ref", help="Cofre vault-<16 hex> do armazenamento privado")
    rehydrate_cmd.add_argument("--output", type=Path, required=True, help="Arquivo reidratado de saída")

    export_cmd = sub.add_parser("export", help="Exportação sanitizada: só os arquivos indicados, sem cofre e sem resíduo.")
    export_cmd.add_argument("files", type=Path, nargs="+", help="Arquivos já pseudonimizados (lista positiva)")
    export_cmd.add_argument("--output", type=Path, required=True, help="ZIP de saída")
    export_cmd.add_argument("--case-dir", type=Path, help="Pasta do caso (contagens em privacy_summary.json)")

    audit_cmd = sub.add_parser("cnj-audit", help="Gera registro de governança de IA (Res. CNJ 332/2020 e 615/2025).")
    audit_cmd.add_argument("case_dir", type=Path, help="Diretório do caso processado (contendo manifest.json)")
    audit_cmd.add_argument("--model-info", default="unspecified", help="Identificação do modelo de IA utilizado")
    audit_cmd.add_argument("--human-reviewer", help="Nome/OAB do(a) revisor(a) humano(a) responsável")
    audit_cmd.add_argument("--output", type=Path, help="Arquivo JSON de saída (padrão: <case_dir>/cnj615_audit.json)")

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "redact":
            result = redact_file(args.input, args.output, names=args.names, vault_ref=args.vault_ref,
                                 vault_path=args.vault, case_dir=args.case_dir)
            if result["vault_inside_case"]:
                result["warning"] = "Cofre dentro da pasta do caso: fica fora dos pacotes, mas prefira o armazenamento privado."
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0

        if args.command == "rehydrate":
            if not (args.vault or args.vault_ref):
                raise ValueError("Informe --vault ou --vault-ref")
            print(json.dumps(rehydrate_file(args.input, args.output, vault_ref=args.vault_ref, vault_path=args.vault),
                             ensure_ascii=False, indent=2))
            return 0

        if args.command == "export":
            result = sanitized_export(args.files, args.output, case_dir=args.case_dir)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if result["sanitized"] else 3

        if args.command == "cnj-audit":
            record = build_cnj615_audit_record(
                args.case_dir,
                model_info=args.model_info,
                human_reviewer=args.human_reviewer,
            )
            out_path = args.output or (args.case_dir.resolve() / "cnj615_audit.json")
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(json.dumps(record, ensure_ascii=False, indent=2))
            return 0

        return 2
    except Exception as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
