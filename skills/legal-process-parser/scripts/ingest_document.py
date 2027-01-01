from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import time
from pathlib import Path
from typing import Any

try:
    from .helpers import (
        archive_current_run,
        build_audit_report,
        build_andamento_report,
        build_chronology,
        build_compliance_report,
        build_cumulative_report,
        build_controversy_matrix,
        build_deadlines_report,
        build_document_matrix,
        build_evidence_map,
        build_image_index,
        build_index_records,
        build_fact_evidence_norm_request_markdown,
        build_fact_evidence_norm_request_matrix,
        build_legal_narrative,
        build_legal_narrative_markdown,
        build_legal_basis_markdown,
        build_legal_basis_plan,
        build_manifestation_checklist,
        build_pages,
        build_problematic_pages_report,
        build_piece_draft,
        build_pieces_markdown,
        build_procedural_summary,
        build_quality_gate,
        build_quality_gate_markdown,
        build_structured_markdown,
        classify_process,
        compute_coverage,
        consolidate_visual_inventory,
        copy_original,
        detect_text_encoding,
        extract_pdf_visuals,
        extract_referenced_visuals,
        extract_pages_with_ocr,
        identify_pieces,
        load_image_descriptions,
        load_page_descriptions,
        now_utc,
        sha256_file,
        write_json,
        write_jsonl,
        write_process_bundle,
    )
except ImportError:  # direct execution: python scripts/ingest_document.py
    from helpers import (  # type: ignore
        archive_current_run,
        build_audit_report,
        build_andamento_report,
        build_chronology,
        build_compliance_report,
        build_cumulative_report,
        build_controversy_matrix,
        build_deadlines_report,
        build_document_matrix,
        build_evidence_map,
        build_image_index,
        build_index_records,
        build_fact_evidence_norm_request_markdown,
        build_fact_evidence_norm_request_matrix,
        build_legal_narrative,
        build_legal_narrative_markdown,
        build_legal_basis_markdown,
        build_legal_basis_plan,
        build_manifestation_checklist,
        build_pages,
        build_problematic_pages_report,
        build_piece_draft,
        build_pieces_markdown,
        build_procedural_summary,
        build_quality_gate,
        build_quality_gate_markdown,
        build_structured_markdown,
        classify_process,
        compute_coverage,
        consolidate_visual_inventory,
        copy_original,
        detect_text_encoding,
        extract_pdf_visuals,
        extract_referenced_visuals,
        extract_pages_with_ocr,
        identify_pieces,
        load_image_descriptions,
        load_page_descriptions,
        now_utc,
        sha256_file,
        write_json,
        write_jsonl,
        write_process_bundle,
    )

try:
    from .media_evidence import load_media_transcript, media_state
    from .document_formats import media_kind
except ImportError:
    from media_evidence import load_media_transcript, media_state
    from document_formats import media_kind

try:
    from .case_lock import case_lock, locked
    from .case_memory import ENGINE_VERSION, engine_fingerprint, identity, update_memory, query_memory, atomic_json
    from .resumable_pdf import extract as extract_resumable, render as render_resumable, dependency_versions, extraction_fingerprint
    from .corpus_analysis import passages
    from .legal_review import finalize
    from .recovery import build_recovery_report
    from .evidence_coverage import write_matrix
    from .intake_ledger import categorize, labels_by_sha, load_ledger, preserve_refused, record as record_intake
    from .corpus_reports import write_corpus_reports
except ImportError:
    from case_lock import case_lock, locked
    from case_memory import ENGINE_VERSION, engine_fingerprint, identity, update_memory, query_memory, atomic_json
    from resumable_pdf import extract as extract_resumable, render as render_resumable, dependency_versions, extraction_fingerprint
    from corpus_analysis import passages
    from legal_review import finalize
    from recovery import build_recovery_report
    from evidence_coverage import write_matrix
    from intake_ledger import categorize, labels_by_sha, load_ledger, preserve_refused, record as record_intake
    from corpus_reports import write_corpus_reports


MODES = (
    "INGEST",
    "AUDIT_FULL",
    "QUERY",
    "COMPARE",
    "EVIDENCE_ANALYSIS",
    "DECISION_ANALYSIS",
    "PLEADING_AUDIT",
    "CALCULATION_SUPPORT",
    "PETITION_DRAFT",
    "PROCEDURAL_ANALYSIS",
    "UPDATE",
)

TASKS = (
    "ingest",
    "audit",
    "analyze",
    "petition",
    "deadlines",
    "evidence",
)

BASE_ARTIFACTS = (
    "manifest.json",
    "processo_estruturado.md",
    "processo_completo.md",
    "pages.jsonl",
    "index.jsonl",
    "image_inventory.json",
    "images/index.json",
    "legal_basis.json",
    "base_legal.md",
    "quality_gate.json",
    "quality_gate.md",
    "checkpoints.jsonl",
    "indice_pecas.md",
    "paginas_problematicas.md",
    "relatorio_processual.md",
    "processo_completo.zip",
    "case_memory.json",
    "memoria_processual.md",
    "indice_juridico.json",
    "indice_juridico.md",
    "passages.jsonl",
    "recovery_findings.json",
    "matriz_cobertura_probatoria.json",
    "matriz_cobertura_probatoria.md",
)

ANALYSIS_ARTIFACTS = (
    "andamento_processual.json",
    "relatorio_andamento.md",
    "cronologia.md",
    "matriz_controversias.md",
    "matriz_documental.md",
    "mapa_provas.md",
    "matriz_fato_prova_norma_pedido.json",
    "matriz_fato_prova_norma_pedido.md",
    "relatorio_conformidade.md",
    "legal_narrative.json",
    "analise_juridica.md",
)

TASK_ARTIFACTS = {
    "ingest": BASE_ARTIFACTS,
    "audit": BASE_ARTIFACTS + ANALYSIS_ARTIFACTS + ("relatorio_auditoria.md", "pendencias_e_prazos.md", "checklist_manifestacao.md", "minuta_peca.md"),
    "analyze": BASE_ARTIFACTS + ANALYSIS_ARTIFACTS,
    "petition": BASE_ARTIFACTS + ANALYSIS_ARTIFACTS + ("checklist_manifestacao.md", "minuta_peca.md"),
    "deadlines": BASE_ARTIFACTS + ("andamento_processual.json", "relatorio_andamento.md", "pendencias_e_prazos.md"),
    "evidence": BASE_ARTIFACTS + ("andamento_processual.json", "mapa_provas.md", "matriz_documental.md"),
}

TASK_BY_MODE = {
    "AUDIT_FULL": "audit",
    "PETITION_DRAFT": "petition",
    "PROCEDURAL_ANALYSIS": "analyze",
    "EVIDENCE_ANALYSIS": "evidence",
    "CALCULATION_SUPPORT": "deadlines",
}

VISION_POLICIES = ("required", "best_effort", "off")
VISION_PROVIDERS = ("none", "sidecar", "agent_review")


def resolve_task(mode: str, task: str | None) -> str:
    selected = task or TASK_BY_MODE.get(mode, "ingest")
    if selected not in TASKS:
        raise ValueError(f"Tarefa inválida: {selected}. Escolha: {', '.join(TASKS)}")
    return selected


def resolve_vision_configuration(
    source: Path,
    output: Path,
    vision_policy: str,
    vision_provider: str,
    image_descriptions: Path | None,
    vision_review: Path | None,
) -> tuple[str, Path | None]:
    """Resolve a provider-neutral semantic-vision sidecar before processing."""
    if vision_policy not in VISION_POLICIES:
        raise ValueError(f"Política de visão inválida: {vision_policy}")
    if vision_provider not in VISION_PROVIDERS:
        raise ValueError(f"Provider de visão inválido: {vision_provider}")
    if vision_policy == "off":
        return "none", None
    candidate = vision_review if vision_provider == "agent_review" else image_descriptions
    if candidate is None and vision_provider == "agent_review":
        default_review = output / "vision_review.json"
        if default_review.is_file():
            candidate = default_review
    if candidate is not None:
        candidate = candidate.resolve()
    needs_provider = source.suffix.lower() == ".pdf"
    if vision_policy == "required" and needs_provider:
        if vision_provider == "none":
            raise ValueError(
                "Visão semântica obrigatória, mas nenhum provider foi escolhido. "
                "Use --vision-provider sidecar --image-descriptions arquivo.json "
                "ou --vision-provider agent_review --vision-review vision_review.json."
            )
        if candidate is None or not candidate.is_file():
            raise ValueError(
                f"Visão semântica obrigatória, mas o provider '{vision_provider}' não possui "
                "um sidecar disponível. Forneça --image-descriptions/--vision-review."
            )
    if candidate is None or not candidate.is_file():
        return "none", None
    descriptions = load_page_descriptions(candidate)
    if vision_policy == "required" and not descriptions:
        raise ValueError("Sidecar obrigatório sem páginas semanticamente revisadas")
    digest = sha256_file(source)
    if any(d.get("source_sha256") != digest for d in descriptions.values()):
        raise ValueError("Sidecar visual sem source_sha256 correspondente ao arquivo; revisão deve ser refeita ou vinculada à fonte correta")
    if vision_policy == "required":
        try:
            payload = json.loads(candidate.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"Sidecar de visão semântica inválido: {candidate} ({exc})") from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("pages"), (dict, list)):
            raise ValueError(
                "Sidecar obrigatório precisa conter a coleção 'pages' com a descrição da página inteira; "
                "consulte templates/vision_review.json."
            )
    return vision_provider, candidate


EMBEDDED_RE = re.compile(r"^(VISUAL_REVIEW_REQUIRED|AUDIO_TRANSCRIPTION_REQUIRED|EMBEDDED_REVIEW_REQUIRED): "
                         r"(?:entrada|mídia|anexo) '(?P<name>[^']+)'.*?\(SHA-256: (?P<sha>[a-f0-9]{64})\)")
EMBEDDED_REVIEW = {"VISUAL_REVIEW_REQUIRED": "visual", "AUDIO_TRANSCRIPTION_REQUIRED": "media",
                   "EMBEDDED_REVIEW_REQUIRED": "extraction"}


def embedded_pending(warnings: list[str]) -> list[dict[str, str]]:
    """Items inside ZIP/e-mail resolved only by ingesting the same bytes individually."""
    items = []
    for warning in warnings:
        match = EMBEDDED_RE.match(warning)
        if match:
            items.append({"name": match.group("name"), "sha256": match.group("sha"),
                          "review": EMBEDDED_REVIEW[match.group(1)]})
    return items


def _load_json(path: Path) -> dict[str, Any] | None:
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return None


def _remove_stale_generated(output: Path, stale_names: set[str],
                            previous: dict[str, Any] | None,
                            protected: list[Path]) -> None:
    """Remove only files whose bytes still match the previous generated manifest."""
    if not previous:
        return
    previous_hashes = previous.get("artifact_hashes") or {}
    if not isinstance(previous_hashes, dict):
        return
    protected_resolved = {path.resolve() for path in protected}
    for relative_name, expected_hash in previous_hashes.items():
        if not isinstance(relative_name, str) or not isinstance(expected_hash, str):
            continue
        if not any(relative_name == name.rstrip("/") or relative_name.startswith(name.rstrip("/") + "/") for name in stale_names):
            continue
        path = output / relative_name
        resolved = path.resolve()
        if not resolved.is_relative_to(output.resolve()) or resolved in protected_resolved or not path.is_file():
            continue
        if sha256_file(path) == expected_hash:
            path.unlink()


def query_index(index_path: Path, query: str) -> list[dict[str, Any]]:
    terms = [term.lower() for term in query.split() if term.strip()]
    results: list[dict[str, Any]] = []
    if not index_path.exists():
        return results
    for line in index_path.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        haystack = f"{record.get('text', '')} {' '.join(record.get('terms', []))}".lower()
        if all(term in haystack for term in terms):
            results.append(record)
    return results


def _refresh_aliases(output: Path) -> None:
    """Attach every received name to its document without rebuilding the whole memory."""
    path = output / "case_memory.json"
    if not path.is_file():
        return
    memory = json.loads(path.read_text(encoding="utf-8-sig"))
    received = labels_by_sha(load_ledger(output))
    changed = False
    for document in memory.get("documents", []):
        aliases = [label for label in received.get(document["sha256"], []) if label != document.get("label", document["name"])]
        if aliases != document.get("aliases", []):
            document["aliases"] = aliases
            changed = True
    if changed:
        atomic_json(path, memory)


def run_ingest(source: Path, output: Path, *args: Any, source_label: str | None = None,
               parent_sha256: str | None = None, **kwargs: Any) -> dict[str, Any]:
    """Ingest one file and record the attempt; a refused file is preserved and stays visible.

    `source_label` keeps the relative path inside the delivered folder or package, so two
    files with the same name stay distinguishable. A refusal is recorded in recebimento.json,
    the bytes are kept in original/ and the coverage matrix lists the item as pending; the
    error is then raised as before.
    """
    source_path = Path(source)
    output_path = Path(output).resolve()
    if not source_path.is_file():
        return _run_ingest(source, output, *args, **kwargs)
    with case_lock(output_path, "ingestão"):
        return _ingest_recorded(source_path, output_path, *args, source_label=source_label, parent_sha256=parent_sha256, **kwargs)


def _ingest_recorded(source: Path, output: Path, *args: Any, source_label: str | None = None,
                     parent_sha256: str | None = None, **kwargs: Any) -> dict[str, Any]:
    source_path, output_path = source, output
    digest = sha256_file(source_path)
    label = source_label or source_path.name
    known = set()
    memory_path = output_path / "case_memory.json"
    if memory_path.is_file():
        try:
            known = {d["sha256"] for d in json.loads(memory_path.read_text(encoding="utf-8-sig")).get("documents", [])}
        except (OSError, ValueError, KeyError, TypeError):
            known = set()
    try:
        known |= {e["sha256"] for e in load_ledger(output_path).get("entries", []) if e.get("status") in {"aceito", "duplicado"}}
    except (OSError, ValueError):
        pass
    try:
        result = _run_ingest(source, output, *args, source_label=label, **kwargs)
    except Exception as error:
        record_intake(output_path, source_path, status="recusado", label=label, reason=f"{type(error).__name__}: {error}",
                      category=categorize(error), parent=parent_sha256, digest=digest)
        preserve_refused(output_path, source_path, digest)
        try:
            if not kwargs.get("defer_corpus"):
                if not memory_path.is_file():
                    update_memory(output_path)
                write_matrix(output_path)
        except Exception:  # the refusal is already recorded; never mask the original error
            pass
        raise
    status = "duplicado" if digest in known and result.get("status") != "reused" else "aceito"
    record_intake(output_path, source_path, status=status, label=label, parent=parent_sha256, digest=digest)
    if not kwargs.get("defer_corpus"):
        _refresh_aliases(output_path)
    if status == "duplicado":
        result.setdefault("intake", {})["duplicate_of"] = digest
    return result


def _run_ingest(
    source: Path,
    output: Path,
    mode: str = "INGEST",
    chunk_size: int = 50,
    force: bool = False,
    use_ocr: bool = False,
    ocr_language: str = "por+eng",
    ocr_dpi: int = 200,
    image_descriptions: Path | None = None,
    vision_mode: str = "always",
    render_dpi: int = 150,
    task: str | None = None,
    confirmed_scope: bool = False,
    vision_policy: str = "best_effort",
    vision_provider: str = "sidecar",
    vision_review: Path | None = None,
    output_encoding: str = "utf-8",
    legal_review: Path | None = None,
    media_transcripts: Path | None = None,
    source_label: str | None = None,
    defer_corpus: bool = False,
) -> dict[str, Any]:
    started_at = time.perf_counter()
    if defer_corpus and legal_review:
        raise ValueError("Revisão jurídica exige o estado do caso atualizado; não usar com ingestão adiada em lote")
    task = resolve_task(mode, task)
    source = source.resolve()
    output = output.resolve()
    if not source.is_file():
        raise FileNotFoundError(f"Arquivo de entrada não encontrado: {source}")
    try:
        from .document_formats import inspect_format
    except ImportError:
        from document_formats import inspect_format
    source_format = inspect_format(source)
    if media_transcripts is not None:
        media_transcripts = media_transcripts.resolve()
        if source_format != "audio_video":
            raise ValueError("--media-transcripts só se aplica a arquivo de áudio ou vídeo")
        if not media_transcripts.is_file():
            raise FileNotFoundError(f"Transcrição de mídia não encontrada: {media_transcripts}")
    if output_encoding not in {"utf-8", "utf-8-sig"}:
        raise ValueError("A codificação de saída deve ser utf-8 ou utf-8-sig")
    if vision_mode == "never":
        vision_policy = "off"
    active_vision_provider, vision_sidecar = resolve_vision_configuration(
        source, output, vision_policy, vision_provider, image_descriptions, vision_review
    )
    output.mkdir(parents=True, exist_ok=True)
    digest = sha256_file(source)
    # Preserve user-provided reviews BEFORE replacing any generated output.
    original_legal_review = legal_review.resolve() if legal_review else None
    if legal_review:
        payload = json.loads(legal_review.read_text(encoding="utf-8-sig"))
        legal_review = output / "review_inputs" / (identity(payload) + ".json")
        atomic_json(legal_review, payload)
    image_descriptions = vision_sidecar
    image_descriptions_digest = sha256_file(image_descriptions) if image_descriptions and image_descriptions.is_file() else None
    media_transcripts_digest = sha256_file(media_transcripts) if media_transcripts else None
    fingerprint = engine_fingerprint()
    config = identity(fingerprint, dependency_versions(), use_ocr, ocr_language, ocr_dpi, vision_mode,
                      vision_policy, active_vision_provider, render_dpi, image_descriptions_digest,
                      sha256_file(legal_review) if legal_review else None, media_transcripts_digest)
    # The cache outlives updates of catalogs, rules and other scripts; `config` still forces a new analysis.
    cache = output / ".cache" / digest / extraction_fingerprint()
    existing = _load_json(output / "manifest.json")
    previous_validation = _load_json(output / "legal_review_validation.json")
    required = list(TASK_ARTIFACTS[task])
    if (
        not force
        and existing
        and existing.get("source", {}).get("sha256") == digest
        and existing.get("schema_version") == "1.2"
        and existing.get("task") == task
        and existing.get("execution_fingerprint") == config
        and bool(existing.get("artifact_hashes"))
        and all((output / name).is_file() and sha256_file(output / name) == value for name, value in existing.get("artifact_hashes", {}).items())
        and existing.get("ocr_requested", False) == use_ocr
        and existing.get("image_descriptions_sha256") == image_descriptions_digest
        and existing.get("media_transcripts_sha256") == media_transcripts_digest
        and existing.get("vision_mode", "always") == vision_mode
        and existing.get("vision_policy", "best_effort") == vision_policy
        and existing.get("vision_provider", "none") == active_vision_provider
        and existing.get("render_dpi", 150) == render_dpi
        and existing.get("encoding", {}).get("output", "utf-8") == output_encoding
        and all((output / name).exists() for name in required)
    ):
        return {"status": "reused", "manifest": existing}

    if existing:
        archive_current_run(output, existing)

    all_artifacts = set(BASE_ARTIFACTS + ANALYSIS_ARTIFACTS + (
        "relatorio_auditoria.md",
        "pendencias_e_prazos.md",
        "checklist_manifestacao.md",
        "minuta_peca.md",
        "legal_review_validation.json",
        "legal_review.json",
        "ficha_estrategica.json",
        "fundamentacao_estrategica.md",
        "legal_basis.json",
        "base_legal.md",
        "assets/pages/",
        "rendered_pages/",
        "images/",
    ))
    protected = [source, *([vision_sidecar] if vision_sidecar else []), *([original_legal_review] if original_legal_review else []),
                 *([media_transcripts] if media_transcripts else [])]
    _remove_stale_generated(output, all_artifacts - set(required), existing, protected)

    preserved_original = copy_original(source, output)
    if source.suffix.lower() == ".pdf":
        texts, extraction_warnings, ocr_pages = extract_resumable(source, cache, use_ocr, ocr_language, ocr_dpi)
    else:
        texts, extraction_warnings, ocr_pages = extract_pages_with_ocr(source, use_ocr=use_ocr, ocr_language=ocr_language, ocr_dpi=ocr_dpi)
    description_overrides = load_image_descriptions(image_descriptions)
    page_descriptions = load_page_descriptions(image_descriptions)
    if page_descriptions:
        mismatched = [n for n, d in page_descriptions.items() if d.get("source_sha256") != digest]
        if mismatched:
            raise ValueError(f"Revisão visual sem vínculo SHA-256 com este arquivo: páginas {mismatched}")
    if source.suffix.lower() == ".pdf" and page_descriptions:
        extra_pages = sorted(set(page_descriptions) - set(range(1, len(texts) + 1)))
        if extra_pages:
            raise ValueError(f"Revisão visual contém páginas inexistentes neste PDF: {extra_pages}")
    if source.suffix.lower() == ".pdf" and vision_policy == "required":
        missing_pages = sorted(set(range(1, len(texts) + 1)) - set(page_descriptions))
        if missing_pages:
            raise ValueError(f"Visão semântica obrigatória sem descrição da página inteira: páginas {missing_pages}")
        without_provider = sorted(number for number, desc in page_descriptions.items()
                                  if desc.get("description_source") not in {"vision_model", "human_review", "external_review"})
        if without_provider:
            raise ValueError(f"Revisão visual sem description_source verificável: páginas {without_provider}")
    render_by_page: dict[int, dict[str, Any]] = {}
    render_warnings: list[str] = []
    assets_pages = output / "assets" / "pages"
    assets_pages.mkdir(parents=True, exist_ok=True)
    if source.suffix.lower() == ".pdf" and vision_policy != "off" and vision_mode != "never":
        render_by_page, render_warnings = render_resumable(source, output / "rendered_pages", cache / "render", render_dpi)
        if (output / "rendered_pages").is_dir():
            shutil.copytree(output / "rendered_pages", assets_pages, dirs_exist_ok=True)
        for number, description in page_descriptions.items():
            actual = render_by_page.get(number, {}).get("sha256")
            if not actual or description.get("render_sha256") != actual:
                raise ValueError(f"Página {number}: revisão visual não corresponde ao hash da renderização atual")
    visuals_by_page: dict[int, list[dict[str, Any]]] = {}
    if source.suffix.lower() == ".pdf":
        visuals_by_page = extract_pdf_visuals(
            source,
            output / "images",
            use_ocr=use_ocr,
            ocr_language=ocr_language,
            descriptions=description_overrides,
            cache=cache,
        )
    else:
        for page_number, page_text in enumerate(texts, start=1):
            referenced = extract_referenced_visuals(page_text, page_number, source.parent, description_overrides)
            if referenced:
                visuals_by_page[page_number] = referenced
        visuals_by_page = consolidate_visual_inventory(visuals_by_page, output / "images")
    pages, injection_findings = build_pages(
        texts,
        ocr_pages=ocr_pages,
        visuals_by_page=visuals_by_page,
        render_by_page=render_by_page,
        page_descriptions=page_descriptions,
        source_kind=source.suffix.lower(),
        vision_mode=vision_mode,
        vision_provider=active_vision_provider,
        vision_policy=vision_policy,
        ocr_requested=use_ocr,
    )
    for page in pages:
        page.source_sha256 = digest
        page.document_id = identity(digest, page.pdf_page)[:24]
    if source_format == "audio_video":
        kind = media_kind(source)
        state = load_media_transcript(media_transcripts, digest, kind) if media_transcripts else media_state(kind)
        for page in pages:
            page.media = state
            if not state["transcript_checked"]:
                page.status = "PARTIAL"
        if state["transcript_checked"]:
            extraction_warnings = [w for w in extraction_warnings if not w.startswith("AUDIO_TRANSCRIPTION_REQUIRED:")]
            extraction_warnings.append(f"Mídia examinada por transcrição registrada ({state['source']}); "
                                       + ("; ".join(state["limitations"]) or "sem limitação declarada"))
    standalone_image_reviewed = source_format == "image" and bool(pages) and all(
        (page.vision or {}).get("semantic_checked") for page in pages)
    if source_format == "image":
        for page in pages:
            page.vision = {**(page.vision or {}), "required": True}
            if not standalone_image_reviewed:
                page.status = "PARTIAL"
        if standalone_image_reviewed:
            extraction_warnings = [w for w in extraction_warnings if not w.startswith("VISUAL_REVIEW_REQUIRED:")]
    classification = classify_process(pages)
    process_id = str(classification.get("numero_processo")) if pages else f"sha256:{digest[:16]}"
    pieces = identify_pieces(pages)
    coverage = compute_coverage(pages, len(texts))
    coverage["own_conversion_complete"] = coverage["full_conversion_complete"]
    coverage["vision_policy"] = vision_policy if vision_mode != "never" else "off"
    coverage["embedded_pending"] = embedded_pending(extraction_warnings)
    coverage["media_review_pending"] = False
    if any(warning.startswith("EMBEDDED_REVIEW_REQUIRED:") for warning in extraction_warnings):
        coverage.update(full_conversion_complete=False, conversion_result="CONVERSAO PARCIAL")
    if source_format == "conversion_required":
        coverage.update(full_conversion_complete=False, own_conversion_complete=False,
                        conversion_result="CONVERSAO PENDENTE", conversion_pending=True)
    visual_warnings = [w for w in extraction_warnings if w.startswith("VISUAL_REVIEW_REQUIRED:")]
    if visual_warnings:
        coverage.update(full_conversion_complete=False, conversion_result="CONVERSAO PARCIAL")
        # Entries carrying their own hash have their own matrix row; a standalone image is
        # pending through its visual layer. Only visuals embedded in this file mark it.
        if source_format != "image" and any(not EMBEDDED_RE.match(w) for w in visual_warnings):
            coverage["office_visual_review_pending"] = True
    if any(warning.startswith("AUDIO_TRANSCRIPTION_REQUIRED:") for warning in extraction_warnings):
        coverage.update(full_conversion_complete=False, conversion_result="CONVERSAO PARCIAL",
                        media_review_pending=True)
    recovery = build_recovery_report(pages, digest, extraction_warnings, render_warnings)
    procedural_summary = build_procedural_summary(pages, classification, pieces, coverage)
    legal_basis_plan = build_legal_basis_plan(pages, classification, task)
    analytical = task in {"analyze", "petition", "audit"}
    traceability_matrix = build_fact_evidence_norm_request_matrix(
        pages, procedural_summary, legal_basis_plan, classification, task
    ) if analytical else {}
    legal_narrative = build_legal_narrative(
        pages, classification, procedural_summary, legal_basis_plan, traceability_matrix, task
    ) if analytical else {}
    quality_gate = build_quality_gate(
        pages, coverage, classification, legal_basis_plan, traceability_matrix, task, legal_narrative
    )
    checkpoints: list[dict[str, Any]] = []
    for start in range(1, len(pages) + 1, max(1, chunk_size)):
        chunk = pages[start - 1 : start - 1 + max(1, chunk_size)]
        checkpoints.append(
            {
                "checkpoint": {
                    "inicio": start,
                    "fim": chunk[-1].pdf_page if chunk else start - 1,
                    "sucesso": bool(chunk),
                    "paginas_texto": sum(bool(page.text.strip()) for page in chunk),
                    "paginas_visao": sum(page.source != "native_text" for page in chunk),
                    "text_done": [page.pdf_page for page in chunk if page.text.strip()],
                    "render_done": [page.pdf_page for page in chunk if (page.render or {}).get("validated")],
                    "vision_done": [page.pdf_page for page in chunk if (page.vision or {}).get("semantic_checked")],
                    "ocr_done": [page.pdf_page for page in chunk if (page.ocr or {}).get("used")],
                    "consolidated": [page.pdf_page for page in chunk if (page.consolidation or {}).get("completed")],
                    "paginas_problematicas": [page.pdf_page for page in chunk if page.warnings],
                },
                "created_at": now_utc(),
            }
        )
    if extraction_warnings or render_warnings:
        checkpoints.append({"checkpoint": {"inicio": None, "fim": None, "sucesso": False, "erro": [*extraction_warnings, *render_warnings]}, "created_at": now_utc()})

    confidentiality = "restricted" if any(marker in "\n".join(texts).lower() for marker in ("segredo de justiça", "segredo de justica", "sigilo processual")) else "normal"
    limitations = [*extraction_warnings, *render_warnings]
    if coverage.get("semantic_vision_unavailable"):
        limitations.append("Visão semântica não concluída em uma ou mais páginas; conversão integral não foi declarada.")
    backend_by_format = {
        "docx": "ooxml-safe-text",
        "xlsx": "ooxml-safe-text",
        "odt": "odf-safe-text",
        "ods": "odf-safe-text",
        "rtf": "rtf-safe-text",
        "eml": "eml-safe-parser",
        "zip": "zip-safe-bundle",
        "p7s": "p7s-cms-inspector",
        "image": "media-manifest",
        "audio_video": "media-manifest",
        "pptx": "ooxml-safe-text",
        "conversion_required": "conversion-manifest",
    }
    extraction_backend = (
        ("pypdf/PyPDF2 + OCR" if ocr_pages else "pypdf/PyPDF2")
        if source.suffix.lower() == ".pdf"
        else backend_by_format.get(source_format, "plain-text")
    )
    court_systems_detected = sorted({page.court_system for page in pages if page.court_system})
    manifest: dict[str, Any] = {
        "schema_version": "1.2",
        "engine_version": ENGINE_VERSION,
        "execution_fingerprint": config,
        "process_id": process_id,
        "process_id_criterion": classification.get("numero_processo_criterio"),
        "cited_process_ids": classification.get("numeros_processo_citados", []),
        "court_systems_detected": court_systems_detected,
        "processed_at": now_utc(),
        "mode": mode,
        "task": task,
        "scope_confirmation": bool(confirmed_scope),
        "available_tasks": list(TASKS),
        "vision_policy": vision_policy,
        "vision_provider": active_vision_provider,
        "vision_review_path": vision_sidecar.name if vision_sidecar else None,
        "encoding": {
            "input": detect_text_encoding(source),
            "output": output_encoding,
        },
        "ocr_requested": use_ocr,
        "image_descriptions_sha256": image_descriptions_digest,
        "media_transcripts_sha256": media_transcripts_digest,
        "vision_mode": vision_mode,
        "render_dpi": render_dpi,
        "source": {
            "name": source.name,
            "path": str(source),
            "size_bytes": source.stat().st_size,
            "sha256": digest,
            "pages": len(texts),
            "preserved_path": preserved_original.relative_to(output).as_posix(),
            "extraction_backend": extraction_backend,
            "page_unit": "pdf_page" if source_format == "pdf" else "logical_segment",
            "label": (source_label or source.name).replace("\\", "/"),
        },
        "confidentiality": confidentiality,
        "coverage": coverage,
        "recovery": {"status": recovery["status"], "findings": len(recovery["findings"]),
                     "queue": len(recovery["queue"]), "path": "recovery_findings.json"},
        "classification": classification,
        "legal_basis": {
            "area": legal_basis_plan.get("area"),
            "domain_key": legal_basis_plan.get("domain_key"),
            "confidence": legal_basis_plan.get("classification_confidence"),
            "sources": len(legal_basis_plan.get("legal_sources", [])),
            "verification_status": legal_basis_plan.get("verification", {}).get("status", "provisional"),
        },
        "quality_gate": {
            "status": quality_gate.get("status", "review_required"),
            "blocking_gates": quality_gate.get("blocking_gates", []),
            "can_describe_corpus": quality_gate.get("can_describe_corpus", False),
            "can_issue_final_legal_conclusion": quality_gate.get("can_issue_final_legal_conclusion", False),
        },
        "legal_narrative": {
            "status": legal_narrative.get("status", "review_required"),
            "paragraphs": len(legal_narrative.get("paragraphs", [])),
            "source_coverage": len([item for item in legal_narrative.get("paragraphs", []) if item.get("source", {}).get("document_id")]),
            "style_check_passed": legal_narrative.get("prohibited_phrase_check", {}).get("passed", False),
        },
        "pieces": pieces,
        "warnings": [*extraction_warnings, *render_warnings],
        "prompt_injection_findings": injection_findings,
        "visual_inventory": [visual for page in pages for visual in (page.visuals or [])],
        "visual_coverage": {
            "elements": coverage.get("visual_elements", 0),
            "pages": coverage.get("pages_with_visuals", 0),
            "reviewed": coverage.get("visual_descriptions_reviewed", 0),
            "pending": coverage.get("visual_descriptions_pending", 0),
            "semantic_required": coverage.get("semantic_vision_required", 0),
            "semantic_completed": coverage.get("semantic_vision_completed", 0),
            "semantic_unavailable": coverage.get("semantic_vision_unavailable", 0),
        },
        "checkpoints": checkpoints,
        "generated_files": list(required) + ["images/", "rendered_pages/", "assets/pages/"],
        "procedural_artifacts": {
            "events": len(procedural_summary["events"]),
            "deadlines": len(procedural_summary["deadlines"]),
            "evidence_mentions": len(procedural_summary["evidence"]),
            "pending_pages": len(procedural_summary["pending_pages"]),
            "tasks": len(procedural_summary["tasks"]),
            "status": procedural_summary["status"],
        },
        "limitations": [
            *limitations,
            *(["Páginas sem camada textual útil foram marcadas para OCR/visão."] if any(page.source == "needs_ocr_or_vision" for page in pages) else []),
        ],
    }

    image_index = build_image_index(pages)
    problematic_pages = build_problematic_pages_report(pages)
    structured_markdown = build_structured_markdown(pages, classification)
    media_layers = [page.media for page in pages if page.media and page.media.get("transcript_checked")]
    if media_layers:
        # The transcript is content of the records, examined like any page layer.
        structured_markdown += "\n\n## Transcrição registrada da mídia\n\n" + "\n\n".join(
            "```text\n" + layer["layer_text"] + "\n```\n\n" + "\n".join(f"- Limitação: {item}" for item in layer["limitations"])
            for layer in media_layers) + "\n"

    write_json(output / "manifest.json", manifest, encoding=output_encoding)
    if "andamento_processual.json" in required:
        write_json(output / "andamento_processual.json", procedural_summary, encoding=output_encoding)
    write_jsonl(output / "pages.jsonl", (page.to_dict() for page in pages), encoding=output_encoding)
    write_jsonl(output / "passages.jsonl", passages(pages), encoding=output_encoding)
    write_jsonl(output / "index.jsonl", build_index_records(pages, process_id), encoding=output_encoding)
    write_json(
        output / "image_inventory.json",
        {"images": manifest["visual_inventory"], "coverage": manifest["visual_coverage"], "index": image_index},
        encoding=output_encoding,
    )
    write_json(output / "legal_basis.json", legal_basis_plan, encoding=output_encoding)
    if "legal_narrative.json" in required:
        write_json(output / "legal_narrative.json", legal_narrative, encoding=output_encoding)
    write_json(output / "quality_gate.json", quality_gate, encoding=output_encoding)
    write_json(output / "recovery_findings.json", recovery, encoding=output_encoding)
    (output / "images").mkdir(parents=True, exist_ok=True)
    write_json(output / "images" / "index.json", image_index, encoding=output_encoding)
    write_jsonl(output / "checkpoints.jsonl", checkpoints, encoding=output_encoding)
    (output / "processo_estruturado.md").write_text(structured_markdown, encoding=output_encoding)
    (output / "processo_completo.md").write_text(structured_markdown, encoding=output_encoding)
    (output / "indice_pecas.md").write_text(build_pieces_markdown(pieces), encoding=output_encoding)
    (output / "paginas_problematicas.md").write_text(problematic_pages, encoding=output_encoding)
    (output / "base_legal.md").write_text(build_legal_basis_markdown(legal_basis_plan), encoding=output_encoding)
    if "analise_juridica.md" in required:
        (output / "analise_juridica.md").write_text(build_legal_narrative_markdown(legal_narrative), encoding=output_encoding)
    (output / "quality_gate.md").write_text(build_quality_gate_markdown(quality_gate), encoding=output_encoding)
    if "matriz_fato_prova_norma_pedido.json" in required:
        write_json(output / "matriz_fato_prova_norma_pedido.json", traceability_matrix, encoding=output_encoding)
    if "matriz_fato_prova_norma_pedido.md" in required:
        (output / "matriz_fato_prova_norma_pedido.md").write_text(
            build_fact_evidence_norm_request_markdown(traceability_matrix), encoding=output_encoding
        )
    if "relatorio_andamento.md" in required:
        (output / "relatorio_andamento.md").write_text(build_andamento_report(procedural_summary), encoding=output_encoding)
    if "cronologia.md" in required:
        (output / "cronologia.md").write_text(build_chronology(pages), encoding=output_encoding)
    if "matriz_controversias.md" in required:
        (output / "matriz_controversias.md").write_text(build_controversy_matrix(pages), encoding=output_encoding)
    if "matriz_documental.md" in required:
        (output / "matriz_documental.md").write_text(build_document_matrix(pieces, pages), encoding=output_encoding)
    if "mapa_provas.md" in required:
        (output / "mapa_provas.md").write_text(build_evidence_map(procedural_summary), encoding=output_encoding)
    if "pendencias_e_prazos.md" in required:
        (output / "pendencias_e_prazos.md").write_text(build_deadlines_report(procedural_summary), encoding=output_encoding)
    if "checklist_manifestacao.md" in required:
        (output / "checklist_manifestacao.md").write_text(build_manifestation_checklist(procedural_summary), encoding=output_encoding)
    if "minuta_peca.md" in required:
        (output / "minuta_peca.md").write_text(build_piece_draft(procedural_summary), encoding=output_encoding)
    if "relatorio_conformidade.md" in required:
        (output / "relatorio_conformidade.md").write_text(build_compliance_report(procedural_summary), encoding=output_encoding)
    if "relatorio_auditoria.md" in required:
        (output / "relatorio_auditoria.md").write_text(build_audit_report(pages, classification, pieces, coverage, mode), encoding=output_encoding)
    if defer_corpus:
        # Batch mode: the case-wide state is rebuilt once at the end (finalize_corpus).
        memory = None
        manifest["corpus_deferred"] = True
    else:
        memory = _refresh_corpus(output, manifest, quality_gate, required, task=task, mode=mode,
                                 output_encoding=output_encoding)
    if previous_validation:
        if memory is None or previous_validation.get("corpus_revision") != memory["corpus_revision"]:
            previous_validation.update(status="stale", errors=["Conteúdo textual/visual ou uploads alterados exigem reavaliação jurídica."])
        elif not legal_review:
            previous_validation.update(status="stale", errors=["Artefatos regenerados: revalidar a revisão preservada antes de usá-la como entrega atual."])
        atomic_json(output / "legal_review_validation.json", previous_validation)
        manifest["legal_review"] = previous_validation
        manifest["generated_files"].append("legal_review_validation.json")
    if legal_review:
        validation = finalize(output, legal_review)
        # finalize() updates the manifest with its own deliverables and bundle.
        # Reload it before calculating the final artifact hashes so that the
        # outer ingestion pass cannot erase fundamentacao_estrategica.md or a
        # newly written validation receipt.
        manifest = _load_json(output / "manifest.json") or manifest
        manifest["legal_review"] = validation
        manifest["generated_files"] = list(dict.fromkeys(
            manifest.get("generated_files", []) + ["legal_review_validation.json"]
        ))
        if not validation["errors"]:
            manifest["generated_files"] = list(dict.fromkeys(
                manifest["generated_files"] + [
                    "legal_review.json", "ficha_estrategica.json", "fundamentacao_estrategica.md"
                ]
            ))
    manifest["artifact_hashes"] = {
        name: sha256_file(output / name) for name in manifest["generated_files"]
        if name not in {"manifest.json", "processo_completo.zip"} and (output / name).is_file()
    }
    for folder in ("images", "rendered_pages", "assets/pages"):
        for asset in (output / folder).rglob("*"):
            if asset.is_file():
                manifest["artifact_hashes"][asset.relative_to(output).as_posix()] = sha256_file(asset)
    manifest["execution_metrics"] = {"elapsed_seconds": round(time.perf_counter() - started_at, 3)}
    write_json(output / "manifest.json", manifest, encoding=output_encoding)
    if not defer_corpus:
        write_process_bundle(output)
    return {"status": "processed", "manifest": manifest}


def _refresh_corpus(output: Path, manifest: dict[str, Any], quality_gate: dict[str, Any], required: list[str] | tuple[str, ...],
                    *, task: str, mode: str, output_encoding: str = "utf-8") -> dict[str, Any]:
    """Case-wide state: memory, case-wide reports, coverage matrix, gate and cumulative report."""
    memory = update_memory(output)
    # Analytical reports describe the whole case, not only the file ingested now.
    corpus_written = write_corpus_reports(output, memory, required, task=task, mode=mode, encoding=output_encoding)
    if corpus_written:
        manifest["corpus_reports"] = {"documents": len(memory["documents"]), "files": corpus_written,
                                      "meaning": "Markdown analítico sobre todos os documentos da memória; JSON por execução descreve o arquivo atual."}
    evidence_matrix = write_matrix(output, memory)
    quality_gate["gates"]["evidence_coverage"] = {
        "status": "passed" if evidence_matrix["status"] == "complete" else (
            "partial" if evidence_matrix["status"] == "partial" else "review_required"),
        "state": evidence_matrix["status"], "line": evidence_matrix["reconference_line"],
        "path": "matriz_cobertura_probatoria.md"}
    quality_gate["blocking_gates"] = [name for name, gate in quality_gate["gates"].items() if gate["status"] != "passed"]
    quality_gate["status"] = "passed" if not quality_gate["blocking_gates"] else "review_required"
    quality_gate["rules"] = list(dict.fromkeys([*quality_gate.get("rules", []),
        "Omissão não é estado de entrega: todo item pendente exige exame ou impossibilidade registrada."]))
    write_json(output / "quality_gate.json", quality_gate, encoding=output_encoding)
    (output / "quality_gate.md").write_text(build_quality_gate_markdown(quality_gate), encoding=output_encoding)
    manifest["quality_gate"].update(status=quality_gate["status"], blocking_gates=quality_gate["blocking_gates"])
    manifest["evidence_coverage"] = {"status": evidence_matrix["status"], "counts": evidence_matrix["counts"],
                                     "path": "matriz_cobertura_probatoria.md"}
    report = build_cumulative_report(output) + "\n## Memória e pesquisa cumulativa\n\nConsulte [memoria_processual.md](memoria_processual.md) para todas as fontes preservadas e [indice_juridico.md](indice_juridico.md) para páginas, fatos, normas, teses e pedidos vinculados.\n"
    (output / "relatorio_processual.md").write_text(report, encoding=output_encoding)
    return memory


@locked("reconstrução do caso")
def finalize_corpus(output: Path, *, encoding: str = "utf-8", bundle: bool = True) -> dict[str, Any]:
    """Rebuild the case-wide state once after a deferred batch of ingestions."""
    output = output.resolve()
    manifest = _load_json(output / "manifest.json")
    if not manifest:
        try:
            from .case_memory import update_memory as rebuild
        except ImportError:
            from case_memory import update_memory as rebuild
        memory = rebuild(output)
        write_matrix(output, memory)
        return {"status": "no_accepted_document", "memory": memory}
    quality_gate = _load_json(output / "quality_gate.json") or {"gates": {}, "rules": []}
    task = manifest.get("task", "ingest")
    required = list(TASK_ARTIFACTS.get(task, BASE_ARTIFACTS))
    memory = _refresh_corpus(output, manifest, quality_gate, required, task=task,
                             mode=str(manifest.get("mode", "INGEST")), output_encoding=encoding)
    manifest.pop("corpus_deferred", None)
    manifest["generated_files"] = list(dict.fromkeys(manifest.get("generated_files", []) + [
        name for name in ("recebimento.json", "recebimento.md") if (output / name).is_file()]))
    manifest["artifact_hashes"] = {name: sha256_file(output / name) for name in manifest["generated_files"]
                                   if name not in {"manifest.json", "processo_completo.zip"} and (output / name).is_file()}
    for folder in ("images", "rendered_pages", "assets/pages"):
        for asset in (output / folder).rglob("*"):
            if asset.is_file():
                manifest["artifact_hashes"][asset.relative_to(output).as_posix()] = sha256_file(asset)
    write_json(output / "manifest.json", manifest, encoding=encoding)
    if bundle:
        write_process_bundle(output)
    return {"status": "finalized", "memory": memory, "manifest": manifest}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Ingere e estrutura um processo sem alterar o original.")
    parser.add_argument("input", type=Path, help="PDF, TXT ou MD; no modo QUERY, diretório de saída")
    parser.add_argument("--output", type=Path, default=Path("processo_saida"), help="Diretório de saída")
    parser.add_argument("--mode", choices=MODES, default="INGEST")
    parser.add_argument("--task", choices=TASKS, help="Executa somente a tarefa solicitada; se omitido, deriva do modo")
    parser.add_argument("--confirm-scope", action="store_true", help="Confirma que a IA perguntou e o usuário aprovou o escopo")
    parser.add_argument("--chunk-size", type=int, default=50, help="Páginas por checkpoint")
    parser.add_argument("--ocr", action="store_true", help="Tenta OCR apenas em páginas PDF sem texto útil")
    parser.add_argument("--ocr-language", default="por+eng", help="Idiomas do Tesseract, por exemplo por+eng")
    parser.add_argument("--ocr-dpi", type=int, default=200, help="DPI usado ao rasterizar páginas para OCR")
    parser.add_argument("--image-descriptions", type=Path, help="JSON com descrições semânticas revisadas por image_id")
    parser.add_argument("--vision-mode", choices=("always", "auto", "never"), default="always", help="Política de visão semântica; sempre é o padrão")
    parser.add_argument("--render-dpi", type=int, default=150, help="DPI da renderização integral das páginas PDF")
    parser.add_argument("--vision-policy", choices=VISION_POLICIES, default="best_effort", help="Política: required, best_effort ou off")
    parser.add_argument("--require-semantic-vision", action="store_const", const="required", dest="vision_policy", help="Atalho para --vision-policy required")
    parser.add_argument("--vision-provider", choices=VISION_PROVIDERS, default="sidecar", help="Provider: sidecar ou agent_review")
    parser.add_argument("--vision-review", type=Path, help="vision_review.json preenchido pelo agente")
    parser.add_argument("--encoding", choices=("utf-8", "utf-8-sig"), default="utf-8", dest="output_encoding", help="Codificação dos arquivos de saída")
    parser.add_argument("--query", help="Termos exatos para o modo QUERY")
    parser.add_argument("--legal-review", type=Path, help="Síntese jurídica estruturada produzida pela IA, conforme schemas/legal_review.schema.json")
    parser.add_argument("--media-transcripts", type=Path, help="Transcrição auditável da mídia (schemas/media_transcript.schema.json), vinculada ao SHA-256")
    parser.add_argument("--force", action="store_true", help="Reprocessa mesmo com o mesmo SHA-256")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.mode == "QUERY":
            index = args.input / "index.jsonl" if args.input.is_dir() else args.input
            if not args.query:
                raise ValueError("--query é obrigatório no modo QUERY")
            results = query_memory(args.input, args.query) if args.input.is_dir() and (args.input / "case_memory.json").exists() else query_index(index, args.query)
            print(json.dumps({"query": args.query, "matches": results}, ensure_ascii=False, indent=2))
            return 0
        result = run_ingest(
            args.input,
            args.output,
            args.mode,
            args.chunk_size,
            args.force,
            args.ocr,
            args.ocr_language,
            args.ocr_dpi,
            args.image_descriptions,
            args.vision_mode,
            args.render_dpi,
            task=args.task,
            confirmed_scope=args.confirm_scope,
            vision_policy=args.vision_policy,
            vision_provider=args.vision_provider,
            vision_review=args.vision_review,
            output_encoding=args.output_encoding,
            legal_review=args.legal_review,
            media_transcripts=args.media_transcripts,
        )
        print(json.dumps({"status": result["status"], "manifest": result["manifest"]}, ensure_ascii=False, indent=2))
        return int(bool(result["manifest"].get("legal_review", {}).get("errors")))
    except Exception as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
