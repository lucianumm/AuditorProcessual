"""Strict evidence coverage gate: one row per received or cited item, never a silent skip.

Processing is not examination. A file, page, image, audio or video is examined only
when the required layer (text, visual, transcript, frames) was actually recorded.
Every pending item must end as a documented technical impossibility (with the
attempt ladder registered in evidence_attempts.json) or as not received. A pending
item without attempts is an omission: it blocks delivery until executed.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from .case_lock import locked
    from .case_memory import atomic_json, atomic_text, identity, page_revision
    from .case_packet import layer_text, reading_spans, spans_complete
except ImportError:
    from case_lock import locked
    from case_memory import atomic_json, atomic_text, identity, page_revision
    from case_packet import layer_text, reading_spans, spans_complete

ATTEMPTS_FILE = "evidence_attempts.json"
STEPS = ("host_capability", "local_tool", "user_request", "external_authorized")
LADDER_REQUIRED = ("host_capability", "local_tool")
RESULTS = {"failed", "unavailable", "succeeded"}
EXAMINED = {"examinado", "examinado_com_limitacao"}
STATE_LABELS = {
    "examinado": "Examinado",
    "examinado_com_limitacao": "Examinado com limitação",
    "pendente_impossibilidade": "Pendente — impossibilidade técnica",
    "pendente_omissao": "Pendente — OMISSÃO (executar antes de entregar)",
    "nao_recebido": "Não recebido",
}
STATUS_LABELS = {
    "complete": "AUDITORIA COMPLETA",
    "partial": "AUDITORIA PARCIAL",
    "blocked": "AUDITORIA BLOQUEADA",
    "omission": "INCOMPLETA POR OMISSÃO — não entregar",
}
KIND_BY_SUFFIX = {
    ".pdf": "pdf", ".png": "imagem", ".jpg": "imagem", ".jpeg": "imagem", ".webp": "imagem", ".tif": "imagem",
    ".tiff": "imagem", ".bmp": "imagem", ".docx": "office", ".xlsx": "office", ".odt": "office", ".ods": "office",
    ".rtf": "office", ".eml": "e-mail", ".zip": "pacote", ".p7s": "assinatura", ".gif": "imagem", ".heic": "imagem",
    ".heif": "imagem", ".pptx": "office", ".doc": "office", ".xls": "office", ".ppt": "office", ".msg": "e-mail",
    ".rar": "pacote", ".7z": "pacote",
}


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def load_attempts(output: Path) -> dict[str, Any]:
    path = output / ATTEMPTS_FILE
    if not path.is_file():
        return {"schema_version": "1.0", "attempts": [], "missing": []}
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or not isinstance(data.get("attempts"), list) or not isinstance(data.get("missing"), list):
        raise ValueError(f"{ATTEMPTS_FILE} inválido: listas attempts e missing obrigatórias")
    return data


def _memory(output: Path) -> dict[str, Any]:
    return json.loads((output / "case_memory.json").read_text(encoding="utf-8-sig"))


def known_item_ids(memory: dict[str, Any], attempts: dict[str, Any], ledger: dict[str, Any] | None = None) -> set[str]:
    ids = {doc["sha256"] for doc in memory.get("documents", [])}
    for doc in memory.get("documents", []):
        ids.update(item["sha256"] for item in (doc.get("coverage") or {}).get("embedded_pending", []))
    ids.update(item["id"] for item in attempts.get("missing", []))
    ids.update(entry["sha256"] for entry in (ledger or {}).get("entries", []) if entry.get("status") == "recusado")
    return ids


def _ledger(output: Path) -> dict[str, Any]:
    try:
        from .intake_ledger import load_ledger
    except ImportError:
        from intake_ledger import load_ledger
    return load_ledger(output)


@locked("resolução de pendência")
def resolve_item(output: Path, *, item_id: str, by: str, reason: str) -> dict[str, Any]:
    """Link a pending item (refused, embedded) to the ingested document that examined its content."""
    attempts = load_attempts(output)
    memory = _memory(output)
    if item_id not in known_item_ids(memory, attempts, _ledger(output)):
        raise ValueError("item_id desconhecido")
    if by not in {doc["sha256"] for doc in memory.get("documents", [])}:
        raise ValueError("by deve ser o SHA-256 de um documento ingerido (por exemplo, a versão convertida)")
    if not reason.strip():
        raise ValueError("reason obrigatório: por que o documento ingerido equivale ao item pendente")
    record = {"item_id": item_id, "by": by, "reason": reason.strip(), "recorded_at": _now()}
    attempts.setdefault("resolutions", [])
    attempts["resolutions"] = [r for r in attempts["resolutions"] if r.get("item_id") != item_id] + [record]
    atomic_json(output / ATTEMPTS_FILE, attempts)
    return record


@locked("registro de tentativa")
def record_attempt(output: Path, *, item_id: str, step: str, tool: str, result: str, observed: str,
                   affected_issue_ids: list[str] | None = None, decisive: bool = False,
                   authorization_ref: str | None = None) -> dict[str, Any]:
    """Append one attempt of the ladder; the result must be observed, not intended."""
    attempts = load_attempts(output)
    if item_id not in known_item_ids(_memory(output), attempts, _ledger(output)):
        raise ValueError("item_id desconhecido: use o SHA-256 do arquivo/entrada ou o ID de item não recebido")
    if step not in STEPS:
        raise ValueError(f"step deve ser um de {list(STEPS)}")
    if result not in RESULTS:
        raise ValueError(f"result deve ser um de {sorted(RESULTS)}")
    if not tool.strip() or not observed.strip():
        raise ValueError("tool e observed (resultado efetivamente observado) são obrigatórios")
    if step == "external_authorized" and not (authorization_ref or "").strip():
        raise ValueError("Via externa exige authorization_ref: autorização expressa do usuário para enviar a terceiro")
    record = {"item_id": item_id, "step": step, "tool": tool.strip(), "result": result, "observed": observed.strip(),
              "affected_issue_ids": list(dict.fromkeys(affected_issue_ids or [])), "decisive": bool(decisive),
              "authorization_ref": authorization_ref, "recorded_at": _now()}
    record["id"] = identity({k: v for k, v in record.items() if k != "recorded_at"})[:16]
    if not any(item.get("id") == record["id"] for item in attempts["attempts"]):
        attempts["attempts"].append(record)
        atomic_json(output / ATTEMPTS_FILE, attempts)
    return record


@locked("registro de prova não recebida")
def register_missing(output: Path, *, label: str, cited_at: str, description: str,
                     affected_issue_ids: list[str] | None = None, decisive: bool = False) -> dict[str, Any]:
    """Register evidence cited in the records (e.g. 'áudio anexo') that was never received."""
    if not label.strip() or not cited_at.strip() or not description.strip():
        raise ValueError("label, cited_at (onde é citada) e description são obrigatórios")
    attempts = load_attempts(output)
    record = {"label": label.strip(), "cited_at": cited_at.strip(), "description": description.strip(),
              "affected_issue_ids": list(dict.fromkeys(affected_issue_ids or [])), "decisive": bool(decisive)}
    record["id"] = "missing-" + identity(record["label"], record["cited_at"])[:12]
    attempts["missing"] = [item for item in attempts["missing"] if item.get("id") != record["id"]] + [record]
    atomic_json(output / ATTEMPTS_FILE, attempts)
    return record


def _kind(document: dict[str, Any]) -> str:
    pages = document.get("pages", [])
    media = next((page.get("media") for page in pages if page.get("media")), None)
    if media:
        return "vídeo" if media.get("kind") == "video" else "áudio"
    suffix = Path(document.get("name", "")).suffix.lower()
    return KIND_BY_SUFFIX.get(suffix, "texto")


@locked("registro de leitura")
def record_reading(output: Path, *, item_id: str, tool: str, observed: str, pages: list[int] | None = None) -> dict[str, Any]:
    """Reading done outside the local batches (native document viewer of the session), bound to the page content."""
    memory = _memory(output)
    document = next((doc for doc in memory.get("documents", []) if doc["sha256"] == item_id), None)
    if document is None:
        raise ValueError("Item não é documento ingerido neste caso; usar o SHA-256 da matriz")
    if len(tool.strip()) < 3 or len(observed.strip()) < 20:
        raise ValueError("Informar a ferramenta usada e o que foi lido (mínimo de 20 caracteres)")
    existing = {page["pdf_page"]: page for page in document.get("pages", [])}
    chosen = sorted(set(pages)) if pages else sorted(existing)
    unknown = [number for number in chosen if number not in existing]
    if unknown:
        raise ValueError(f"Páginas inexistentes no documento: {_ranges(unknown)}")
    entry = {"item_id": item_id, "tool": tool.strip(), "observed": observed.strip(), "recorded_at": _now(),
             "pages": {f"{item_id}:{number}": page_revision(existing[number]) for number in chosen}}
    data = load_attempts(output)
    data.setdefault("readings", []).append(entry)
    atomic_json(output / ATTEMPTS_FILE, data)
    return {"item_id": item_id, "pages": _ranges(chosen), "tool": entry["tool"]}


def unread_pages(memory: dict[str, Any], spans: dict[tuple[str, str], list[list[int]]] | None = None,
                 readings: list[dict[str, Any]] | None = None, review: dict[str, Any] | None = None) -> dict[str, list[int]]:
    """Pages with text and no valid record that it was read, by document.

    A page described from its image and a transcript made by listening were examined there. An automatic
    transcript is text nobody read yet.
    """
    declared = {(page_id, revision) for entry in readings or [] for page_id, revision in entry.get("pages", {}).items()}
    for record in (review or {}).get("page_reviews") or []:  # substantive review of the page, bound to its content
        if isinstance(record, dict) and record.get("findings") and record.get("reviewed_by"):
            declared.add((record.get("page_id"), record.get("content_revision")))
    for record in (review or {}).get("reading_coverage") or []:
        if isinstance(record, dict) and record.get("method") == "host_observation" and record.get("tool_reference"):
            declared.add((record.get("page_id"), record.get("content_revision"), record.get("layer")))
    unread: dict[str, list[int]] = {}
    for document in memory.get("documents", []):
        for page in document.get("pages", []):
            page_id, media = f"{document['sha256']}:{page['pdf_page']}", page.get("media")
            if media:
                automatic = any("não conferida" in str(item) for item in media.get("limitations", []))
                layer = "media" if media.get("transcript_checked") and automatic else None
            else:
                layer = None if (page.get("vision") or {}).get("semantic_checked") else "text"
            text = layer_text(page, layer) if layer else ""
            if not text or spans_complete((spans or {}).get((page_id, layer), []), len(text)):
                continue
            revision = page_revision(page)
            if (page_id, revision) not in declared and (page_id, revision, layer) not in declared:
                unread.setdefault(document["sha256"], []).append(page["pdf_page"])
    return unread


def _document_row(document: dict[str, Any], unread: list[int]) -> dict[str, Any]:
    coverage = document.get("coverage") or {}
    pages = document.get("pages", [])
    kind = _kind(document)
    textual = kind not in {"imagem", "áudio", "vídeo"}
    required, done, pending, limitations = (["extração", "leitura"] if textual else []), [], [], []
    vision_off = coverage.get("vision_policy") == "off" and kind in {"pdf", "imagem"}
    visual_pages = [page for page in pages if (page.get("vision") or {}).get("required")]
    if visual_pages or vision_off:
        required.append("visual")
        unseen = [page["pdf_page"] for page in visual_pages if not (page.get("vision") or {}).get("semantic_checked")]
        if vision_off:
            pending.append("inspeção visual desativada (--vision-policy off); o gate exige exame visual de cada página")
        elif unseen:
            pending.append(f"inspeção visual não registrada nas páginas {_ranges(unseen)}")
        else:
            done.append("visual")
    media = next((page.get("media") for page in pages if page.get("media")), None)
    units = f"{len(pages)} pág./seg."
    if media:
        required.append("transcrição")
        if media.get("kind") == "video":
            required.append("quadros")
        if media.get("transcript_checked"):
            done.append("transcrição")
            units = f"{media.get('duration_ms', 0) // 1000} s"
            if media.get("kind") == "video" and media.get("frames_checked"):
                done.append("quadros")
            limitations.extend(media.get("limitations", []))
        else:
            pending.append("transcrição integral não registrada (identificar a mídia não é examiná-la)")
    unreadable = [p["pdf_page"] for p in pages if (p.get("vision") or {}).get("outcome") == "unreadable"]
    if unreadable:
        pending.append(f"páginas ilegíveis após exame visual: {_ranges(unreadable)}")
    partial_other = [p["pdf_page"] for p in pages if p.get("status") in {"PARTIAL", "FAILED"}
                     and p["pdf_page"] not in unreadable and not media
                     and not ((p.get("vision") or {}).get("required") and not (p.get("vision") or {}).get("semantic_checked"))]
    if partial_other:
        pending.append(f"camada textual/OCR pendente nas páginas {_ranges(partial_other)}")
    elif textual and pages:
        done.insert(0, "extração")
    if unread:
        if "leitura" not in required:
            required.append("leitura")
        pending.append(f"texto extraído e não lido nas páginas/segmentos {_ranges(unread)}: ler os lotes de case_packet.py ou registrar a leitura (read)")
    elif textual and pages:
        done.append("leitura")
    with_limit = [p["pdf_page"] for p in pages if p.get("status") == "COMPLETE_WITH_LIMITATION"]
    if with_limit:
        limitations.append(f"Páginas examinadas com limitação: {_ranges(with_limit)}")
    if coverage.get("conversion_pending"):
        required.append("conversão")
        pending.append("conteúdo não lido: converter (LibreOffice) ou extrair o pacote e vincular como same_document_version")
    if coverage.get("office_visual_review_pending"):
        required.append("incorporados")
        pending.append("recursos visuais incorporados sem exame (converter a PDF e vincular como same_document_version)")
    pending_total = coverage.get("pages_total", len(pages)) - coverage.get("pages_processed", len(pages))
    if pending_total > 0:
        pending.append(f"{pending_total} página(s) não processadas")
    return {"item_id": document["sha256"], "item": document.get("label") or document.get("name", document["sha256"][:12]),
            "aliases": list(document.get("aliases", [])), "kind": kind,
            "origin": "arquivo recebido", "units": units, "required_layers": required,
            "done_layers": list(dict.fromkeys(done)), "pending_reasons": pending,
            "limitations": list(dict.fromkeys(limitations)), "awaiting_reading_only": bool(unread) and len(pending) == 1}


def _ranges(numbers: list[int]) -> str:
    numbers = sorted(set(numbers))
    parts, start, previous = [], None, None
    for number in numbers:
        if start is None:
            start = previous = number
        elif number == previous + 1:
            previous = number
        else:
            parts.append(f"{start}" if start == previous else f"{start}–{previous}")
            start = previous = number
    if start is not None:
        parts.append(f"{start}" if start == previous else f"{start}–{previous}")
    return ", ".join(parts)


def _ladder_state(item_id: str, attempts: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]:
    mine = [a for a in attempts if a.get("item_id") == item_id]
    negative_steps = {a["step"] for a in mine if a.get("result") in {"failed", "unavailable"}}
    if all(step in negative_steps for step in LADDER_REQUIRED):
        return "pendente_impossibilidade", mine
    return "pendente_omissao", mine


def build_matrix(memory: dict[str, Any], attempts: dict[str, Any], ledger: dict[str, Any] | None = None, *,
                 spans: dict[tuple[str, str], list[list[int]]] | None = None, review: dict[str, Any] | None = None) -> dict[str, Any]:
    documents = memory.get("documents", [])
    unread = unread_pages(memory, spans, attempts.get("readings", []), review)
    rows = {doc["sha256"]: _document_row(doc, unread.get(doc["sha256"], [])) for doc in documents}
    relations = memory.get("document_relations", [])
    attempt_list = attempts.get("attempts", [])
    for row in rows.values():
        row["status"] = ("examinado_com_limitacao" if row["limitations"] else "examinado") if not row["pending_reasons"] else None
    # A linked version that was examined resolves the pending layers of its counterpart.
    for relation in relations:
        if relation.get("relation") != "same_document_version":
            continue
        for left, right in ((relation["older"], relation["newer"]), (relation["newer"], relation["older"])):
            if left in rows and right in rows and rows[left]["status"] is None and rows[right]["status"] in EXAMINED:
                rows[left]["status"] = rows[right]["status"]
                rows[left]["limitations"].append(f"Examinado pela versão vinculada {rows[right]['item']}.")
                rows[left]["resolved_by"] = right
            elif (left == relation["older"] and left in rows and right in rows
                  and rows[left]["status"] is None and rows[right]["status"] is None):
                note = f"versão vinculada {rows[right]['item']} ainda pendente; este item se resolve quando ela for examinada"
                if note not in rows[left]["pending_reasons"]:
                    rows[left]["pending_reasons"].insert(0, note)
    try:
        from .intake_ledger import is_system_file
    except ImportError:
        from intake_ledger import is_system_file
    refused_inside = {(e.get("parent_sha256"), e["label"].rsplit("/", 1)[-1]) for e in (ledger or {}).get("entries", [])
                      if e.get("status") == "recusado" and e.get("parent_sha256")}
    embedded_rows = []
    for doc in documents:
        for entry in (doc.get("coverage") or {}).get("embedded_pending", []):
            if entry["sha256"] in rows:
                continue  # Ingested individually: its own row carries the examination.
            if is_system_file(entry["name"]) or (doc["sha256"], entry["name"].rsplit("/", 1)[-1]) in refused_inside:
                continue  # OS residue, or a refusal already listed with its reason.
            embedded_rows.append({"item_id": entry["sha256"], "item": f"{entry['name']} (dentro de {doc.get('name')})",
                                  "kind": {"media": "mídia", "visual": "imagem/PDF"}.get(entry["review"], "embutido"),
                                  "origin": f"embutido em {doc.get('name')}", "units": "—",
                                  "required_layers": ["extração individual", {"media": "transcrição", "visual": "visual"}.get(entry["review"], "texto")],
                                  "done_layers": [], "limitations": [], "status": None,
                                  "pending_reasons": ["entrada não extraída e ingerida individualmente (mesmo SHA-256)"]})
    refused_rows = []
    try:
        from .intake_ledger import refused_items
    except ImportError:
        from intake_ledger import refused_items
    listed = set(rows) | {row["item_id"] for row in embedded_rows}
    for entry in (ledger or {}).get("entries", []):
        # Accepted at intake and absent from the memory: lost by an interrupted or concurrent run, never "examined".
        if entry.get("status") in {"aceito", "duplicado"} and entry.get("sha256") not in listed:
            listed.add(entry["sha256"])
            refused_rows.append({"item_id": entry["sha256"], "item": entry["label"], "kind": "recebido e ausente do caso",
                                 "origin": "arquivo recebido", "units": f"{entry['size_bytes']} bytes", "required_layers": ["ingestão", "exame"],
                                 "done_layers": [], "limitations": [], "status": None,
                                 "pending_reasons": ["consta do recebimento e não está na memória do caso: ingerir de novo"]})
    for entry in refused_items(ledger or {}, set(rows)):
        refused_rows.append({"item_id": entry["sha256"], "item": entry["label"], "kind": "recusado na ingestão",
                             "origin": "arquivo recebido e recusado" + (f" ({entry['category']})" if entry.get("category") else ""),
                             "units": f"{entry['size_bytes']} bytes", "required_layers": ["ingestão", "exame"],
                             "done_layers": [], "limitations": [], "status": None,
                             "pending_reasons": [entry.get("reason") or "recusado sem motivo registrado",
                                                 "original preservado; converter, pedir outra cópia ou examinar pela sessão"]})
    all_rows = list(rows.values()) + embedded_rows + refused_rows
    for resolution in attempts.get("resolutions", []):
        target = next((r for r in all_rows if r["item_id"] == resolution["item_id"] and r["status"] is None), None)
        source = rows.get(resolution["by"])
        if target is not None and source is not None and source["status"] in EXAMINED:
            target["status"] = source["status"]
            target["limitations"].append(f"Examinado por {source['item']}: {resolution['reason']}")
            target["resolved_by"] = resolution["by"]
    names = [row["item"] for row in all_rows]
    for row in all_rows:
        if names.count(row["item"]) > 1:
            row["item"] = f"{row['item']} [{row['item_id'][:12]}]"
    for row in all_rows:
        if row["status"] is None:
            row["status"], mine = _ladder_state(row["item_id"], attempt_list)
            if any(a.get("result") == "succeeded" for a in mine):
                row["pending_reasons"].append("tentativa declarada bem-sucedida sem o exame registrado; registrar o resultado")
                row["status"] = "pendente_omissao"
        mine = [a for a in attempt_list if a.get("item_id") == row["item_id"]]
        row["attempts"] = [{"step": a["step"], "tool": a["tool"], "result": a["result"], "observed": a["observed"]} for a in mine]
        row["affected_issue_ids"] = sorted({i for a in mine for i in a.get("affected_issue_ids", [])})
        row["decisive"] = any(a.get("decisive") for a in mine)
        row["next_step"] = _next_step(row)
    for item in attempts.get("missing", []):
        all_rows.append({"item_id": item["id"], "item": item["label"], "kind": "não recebido",
                         "origin": f"citado em {item['cited_at']}", "units": "—", "required_layers": ["recebimento"],
                         "done_layers": [], "pending_reasons": [item["description"]], "limitations": [],
                         "status": "nao_recebido", "attempts": [], "affected_issue_ids": item.get("affected_issue_ids", []),
                         "decisive": bool(item.get("decisive")), "next_step": "Solicitar o arquivo ao usuário; conclusões dependentes ficam condicionadas."})
    for row in all_rows:
        row.setdefault("aliases", [])
    counts = {state: sum(row["status"] == state for row in all_rows) for state in STATE_LABELS}
    if counts["pendente_omissao"]:
        status = "omission"
    elif any(row["decisive"] and row["status"] not in EXAMINED for row in all_rows):
        status = "blocked"
    elif counts["pendente_impossibilidade"] or counts["nao_recebido"]:
        status = "partial"
    else:
        status = "complete"
    return {"schema_version": "1.0", "corpus_revision": memory.get("corpus_revision"), "status": status,
            "status_label": STATUS_LABELS[status], "counts": counts, "items": all_rows,
            "reconference_line": reconference_line(counts, status, len(all_rows)),
            "rules": ["Processar (extrair, renderizar, hash, metadados) não é examinar.",
                      "Leitura registrada prova que o conteúdo foi entregue para leitura, não que foi compreendido.",
                      "Omissão não é estado de entrega: item pendente sem tentativa registrada bloqueia a entrega.",
                      "Impossibilidade exige a escada registrada (capacidade da sessão e ferramenta local).",
                      "Conclusões que dependem de item não examinado ficam condicionadas a ele."]}


def _next_step(row: dict[str, Any]) -> str:
    if row["status"] in EXAMINED:
        if any("não conferida" in item for item in row["limitations"]):
            return "Conferir por escuta os trechos decisivos antes de sustentar conclusão neles."
        return "—"
    done = {a["step"] for a in row.get("attempts", []) if a["result"] in {"failed", "unavailable"}}
    missing = [step for step in LADDER_REQUIRED if step not in done]
    if row["status"] == "pendente_omissao":
        names = {"host_capability": "capacidade nativa da sessão (visão/áudio)", "local_tool": "ferramenta local (conversão, lotes, OCR, transcrição offline)"}
        return "Executar o exame ou registrar a tentativa: " + "; ".join(names[step] for step in missing) if missing else "Executar o exame e registrar o resultado."
    return "Pedir ao usuário outro formato, transcrição existente ou conferência humana; via externa só com autorização."


def reconference_line(counts: dict[str, int], status: str, total: int) -> str:
    return (f"Cobertura: {total} itens · {counts['examinado']} examinados · {counts['examinado_com_limitacao']} com limitação · "
            f"{counts['pendente_impossibilidade']} pendentes (impossibilidade) · {counts['nao_recebido']} não recebidos · "
            f"{counts['pendente_omissao']} omissões · Estado: {STATUS_LABELS[status]}")


def matrix_markdown(matrix: dict[str, Any]) -> str:
    def cell(value: Any) -> str:
        text = "; ".join(value) if isinstance(value, list) else str(value)
        return (text or "—").replace("|", "\\|").replace("\n", " ")
    lines = ["# MATRIZ DE COBERTURA PROBATÓRIA", "",
             f"**Estado: {matrix['status_label']}**", "", "> " + matrix["reconference_line"], "",
             "| Item | Tipo | Origem | Unidades | Camadas exigidas | Camadas concluídas | Tentativas | Estado | Pendências e limitações | Questões afetadas | Próximo passo |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    for row in matrix["items"]:
        tries = [f"{a['step']}: {a['tool']} → {a['result']} ({a['observed']})" for a in row.get("attempts", [])]
        # Pending reasons of a row resolved by a linked version were settled there; the limitation says which one.
        notes = (row["pending_reasons"] if row["status"] not in EXAMINED else []) + row["limitations"]
        lines.append("| " + " | ".join(cell(v) for v in (
            row["item"], row["kind"], row["origin"], row["units"], row["required_layers"],
            "todas, pela versão vinculada" if row.get("resolved_by") else row["done_layers"], tries, STATE_LABELS[row["status"]] + (" · decisivo" if row.get("decisive") else ""), notes,
            row.get("affected_issue_ids", []), row["next_step"])) + " |")
    lines += ["", "## Regras", "", *[f"- {rule}" for rule in matrix["rules"]],
              "- Sem execução local, a matriz é declarada pelo modelo, não atestada.", ""]
    return "\n".join(lines)


def write_matrix(output: Path, memory: dict[str, Any] | None = None, review: dict[str, Any] | None = None) -> dict[str, Any]:
    """Matrix of the case; `review` adds the readings it declares with the tool that made them."""
    memory = memory if memory is not None else _memory(output)
    if review is None and (output / "legal_review.json").is_file():
        try:
            review = json.loads((output / "legal_review.json").read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            review = None
    matrix = build_matrix(memory, load_attempts(output), _ledger(output), spans=reading_spans(output, memory),
                          review=review if isinstance(review, dict) else None)
    atomic_json(output / "matriz_cobertura_probatoria.json", matrix)
    atomic_text(output / "matriz_cobertura_probatoria.md", matrix_markdown(matrix))
    return matrix


def coverage_findings(matrix: dict[str, Any], memory: dict[str, Any],
                      review: dict[str, Any] | None = None) -> tuple[list[str], list[dict[str, Any]]]:
    """Errors for omissions; scoped findings for documented gaps and unconferred automatic layers.

    An unexamined item has unknown impact, so without declared issues it constrains every
    conclusion. An examined but unconferred automatic transcript only constrains the facts
    that actually cite it: what relies on no passage of it has nothing to qualify.
    """
    errors: list[str] = []
    findings: list[dict[str, Any]] = []
    documents = {doc["sha256"] for doc in memory.get("documents", [])}
    cited = {source.get("source_sha256") for fact in (review or {}).get("facts", []) if isinstance(fact, dict)
             for source in fact.get("sources", []) if isinstance(source, dict)}
    for row in matrix["items"]:
        if row["status"] == "pendente_omissao":
            errors.append(f"Corpus com cobertura incompleta: resolver camadas pendentes ({row['item']}: "
                          + "; ".join(row["pending_reasons"]) + "). Omissão não é estado de entrega.")
            continue
        if row["status"] in {"pendente_impossibilidade", "nao_recebido"}:
            if row["affected_issue_ids"]:
                scope, targets = "issue", row["affected_issue_ids"]
            elif row["item_id"] in documents:
                scope, targets = "document", [row["item_id"]]
            else:
                scope, targets = "execution", []
            findings.append({
                "id": "EVID-" + identity(row["item_id"], row["status"])[:12], "code": "EVIDENCE_NOT_EXAMINED",
                "category": "coverage", "severity": "blocking" if row["decisive"] else "material", "status": "open",
                "scope": scope, "target_ids": targets,
                "description": f"{row['item']}: {STATE_LABELS[row['status']]} — " + "; ".join(row["pending_reasons"]),
                "impact": "Conclusões que dependem deste item ficam condicionadas a ele; questões independentes seguem.",
                "delivery_effect": ("blocks_issue" if scope == "issue" else "blocks_delivery") if row["decisive"] else "qualifies_conclusion",
                "required_action": row["next_step"], "attempt_ids": [], "resolution": None})
        elif any("não conferida" in item for item in row["limitations"]) and row["item_id"] in documents & cited:
            findings.append({
                "id": "EVID-" + identity(row["item_id"], "asr")[:12], "code": "AUTOMATIC_TRANSCRIPT_NOT_CONFERRED",
                "category": "evidence", "severity": "advisory", "status": "open", "scope": "document",
                "target_ids": [row["item_id"]],
                "description": f"{row['item']}: transcrição automática não conferida por escuta.",
                "impact": "Trecho decisivo da mídia sustenta apenas conclusão condicionada até a conferência.",
                "delivery_effect": "qualifies_conclusion", "required_action": row["next_step"],
                "attempt_ids": [], "resolution": None})
    return errors, findings


def main() -> int:
    parser = argparse.ArgumentParser(description="Matriz de cobertura probatória e registro de tentativas/itens não recebidos.")
    parser.add_argument("output", type=Path)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("matrix", help="Gera matriz_cobertura_probatoria.json/.md")
    attempt = sub.add_parser("attempt", help="Registra uma tentativa observada da escada")
    attempt.add_argument("--item", required=True, help="SHA-256 do arquivo/entrada ou ID missing-…")
    attempt.add_argument("--step", choices=STEPS, required=True)
    attempt.add_argument("--tool", required=True)
    attempt.add_argument("--result", choices=sorted(RESULTS), required=True)
    attempt.add_argument("--observed", required=True, help="O que efetivamente aconteceu (mensagem, erro, ausência)")
    attempt.add_argument("--issue", action="append", default=[], help="Questão afetada (repetível)")
    attempt.add_argument("--decisive", action="store_true", help="A questão central depende essencialmente deste item")
    attempt.add_argument("--authorization-ref")
    missing = sub.add_parser("missing", help="Registra prova citada nos autos e não recebida")
    missing.add_argument("--label", required=True)
    missing.add_argument("--cited-at", required=True)
    missing.add_argument("--description", required=True)
    missing.add_argument("--issue", action="append", default=[])
    missing.add_argument("--decisive", action="store_true")
    resolve = sub.add_parser("resolve", help="Liga item pendente (recusado/embutido) ao documento ingerido que o examinou")
    resolve.add_argument("--item", required=True)
    resolve.add_argument("--by", required=True, help="SHA-256 do documento ingerido (ex.: versão convertida a PDF)")
    resolve.add_argument("--reason", required=True)
    read = sub.add_parser("read", help="Registra leitura feita fora dos lotes locais (visualizador da sessão)")
    read.add_argument("--item", required=True, help="SHA-256 do documento")
    read.add_argument("--tool", required=True)
    read.add_argument("--observed", required=True, help="O que foi lido")
    read.add_argument("--pages", type=int, nargs="*", help="Padrão: todas")
    args = parser.parse_args()
    try:
        if args.command == "read":
            print(json.dumps(record_reading(args.output, item_id=args.item, tool=args.tool, observed=args.observed, pages=args.pages),
                             ensure_ascii=False, indent=2))
        elif args.command == "attempt":
            print(json.dumps(record_attempt(args.output, item_id=args.item, step=args.step, tool=args.tool, result=args.result,
                                            observed=args.observed, affected_issue_ids=args.issue, decisive=args.decisive,
                                            authorization_ref=args.authorization_ref), ensure_ascii=False, indent=2))
        elif args.command == "resolve":
            print(json.dumps(resolve_item(args.output, item_id=args.item, by=args.by, reason=args.reason), ensure_ascii=False, indent=2))
        elif args.command == "missing":
            print(json.dumps(register_missing(args.output, label=args.label, cited_at=args.cited_at, description=args.description,
                                              affected_issue_ids=args.issue, decisive=args.decisive), ensure_ascii=False, indent=2))
        matrix = write_matrix(args.output)
        print(json.dumps({"status": matrix["status"], "reconference_line": matrix["reconference_line"]}, ensure_ascii=False, indent=2))
        return 0 if matrix["status"] != "omission" else 3
    except (ValueError, OSError, KeyError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
