"""Case-wide analytical reports: every document in the memory, not only the last upload.

Each ingestion used to rebuild chronology, audit, evidence map and the other Markdown
reports from the pages of the file being ingested, so a case with 50 uploads showed one.
Here the same builders run per document of case_memory.json and the result is one
report with a corpus table and one section per document; the chronology is a single
table ordered by the actual date. Per-run JSON artifacts keep describing the current file.
"""
from __future__ import annotations

import re
from dataclasses import fields
from datetime import date
from pathlib import Path
from typing import Any, Callable

try:
    from . import helpers as h
except ImportError:
    import helpers as h  # type: ignore

PAGE_FIELDS = {f.name for f in fields(h.Page)}
DATE_RE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")


def page_objects(document: dict[str, Any]) -> list[h.Page]:
    return [h.Page(**{k: v for k, v in page.items() if k in PAGE_FIELDS}) for page in document.get("pages", [])]


def document_label(document: dict[str, Any]) -> str:
    return document.get("label") or document.get("name") or document["sha256"][:12]


def _demote(markdown: str) -> list[str]:
    lines = markdown.strip("\n").splitlines()
    if lines and lines[0].startswith("# "):
        lines = lines[1:]
    return [("#" + line) if line.startswith("#") else line for line in lines]


def _title(markdown: str, fallback: str) -> str:
    first = markdown.lstrip().splitlines()[0] if markdown.strip() else ""
    return first[2:].strip() if first.startswith("# ") else fallback


def _header(title: str, memory: dict[str, Any]) -> list[str]:
    documents = memory.get("documents", [])
    pages = sum(len(d.get("pages", [])) for d in documents)
    lines = [f"# {title} — CASO INTEIRO", "",
             f"> Corpus com **{len(documents)} documentos** e **{pages} páginas/segmentos** (revisão `{str(memory.get('corpus_revision'))[:16]}`). "
             "Cada seção abaixo corresponde a um documento; páginas e folhas são do próprio documento. "
             "Arquivos recusados e itens pendentes estão em `recebimento.md` e `matriz_cobertura_probatoria.md`.", "",
             "| # | Documento | SHA-256 | Páginas/segmentos | Conversão |", "|---|---|---|---|---|"]
    for index, document in enumerate(documents, 1):
        conversion = (document.get("coverage") or {}).get("conversion_result", "—")
        label = document_label(document).replace("|", "/")
        lines.append(f"| {index} | {label} | `{document['sha256'][:16]}` | {len(document.get('pages', []))} | {conversion} |")
    return lines + [""]


def _per_document(memory: dict[str, Any], title: str, render: Callable[[dict[str, Any]], str]) -> str:
    sections, real_title = [], None
    for index, document in enumerate(memory.get("documents", []), 1):
        body = render(document)
        real_title = real_title or _title(body, title)
        sections += [f"## Documento {index} — {document_label(document)} (`{document['sha256'][:16]}`)", "", *_demote(body), ""]
    return "\n".join(_header(real_title or title, memory) + sections) + "\n"


def _iso(value: str) -> str:
    match = DATE_RE.match(value.strip())
    if not match:
        return "9999-99-99 " + value
    day, month, year = (int(x) for x in match.groups())
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return "9999-99-99 " + value


def chronology(memory: dict[str, Any]) -> str:
    rows = []
    for document in memory.get("documents", []):
        for page in page_objects(document):
            for value in page.dates or []:
                snippet = h.normalise_spaces(page.text).replace("|", "\\|")[:160] or "Data identificada sem texto legível"
                rows.append((_iso(value), value, snippet, document_label(document).replace("|", "/"), page))
    lines = _header("CRONOLOGIA PROCESSUAL", memory)[:-1] + ["", "| Data | Evento/trecho | Documento | Fonte |", "|---|---|---|---|"]
    for _, value, snippet, label, page in sorted(rows, key=lambda r: (r[0], r[3], r[4].pdf_page)):
        lines.append(f"| {value} | {snippet} | {label} | [{page.piece} | {h.page_reference(page)}] |")
    if not rows:
        lines.append("| Não identificado | Nenhuma data inequívoca localizada | — | — |")
    lines += ["", "> Datas ordenadas pelo calendário. Datas ambíguas ou incompletas ficam ao final, como escritas na fonte.", ""]
    return "\n".join(lines)


class _Context:
    """Per-document derived structures, computed once per report run."""

    def __init__(self, document: dict[str, Any], task: str):
        self.document = document
        self.pages = page_objects(document)
        self.classification = document.get("classification") or {}
        self.coverage = document.get("coverage") or {}
        self.pieces = h.identify_pieces(self.pages)
        self.summary = h.build_procedural_summary(self.pages, self.classification, self.pieces, self.coverage)
        self._task = task
        self._legal: tuple[dict, dict, dict] | None = None

    def legal(self) -> tuple[dict, dict, dict]:
        if self._legal is None:
            basis = h.build_legal_basis_plan(self.pages, self.classification, self._task)
            matrix = h.build_fact_evidence_norm_request_matrix(self.pages, self.summary, basis, self.classification, self._task)
            narrative = h.build_legal_narrative(self.pages, self.classification, self.summary, basis, matrix, self._task)
            self._legal = (basis, matrix, narrative)
        return self._legal


REPORTS: dict[str, tuple[str, Callable[[_Context, str], str]]] = {
    "relatorio_auditoria.md": ("ANÁLISE JURÍDICA ESTRUTURADA",
                               lambda c, mode: h.build_audit_report(c.pages, c.classification, c.pieces, c.coverage, mode)),
    "matriz_documental.md": ("MATRIZ DOCUMENTAL", lambda c, _: h.build_document_matrix(c.pieces, c.pages)),
    "matriz_controversias.md": ("MATRIZ DE CONTROVÉRSIAS", lambda c, _: h.build_controversy_matrix(c.pages)),
    "mapa_provas.md": ("MAPA DE PROVAS", lambda c, _: h.build_evidence_map(c.summary)),
    "relatorio_andamento.md": ("RELATÓRIO DE ANDAMENTO", lambda c, _: h.build_andamento_report(c.summary)),
    "pendencias_e_prazos.md": ("PENDÊNCIAS E PRAZOS", lambda c, _: h.build_deadlines_report(c.summary)),
    "checklist_manifestacao.md": ("CHECKLIST DE MANIFESTAÇÃO", lambda c, _: h.build_manifestation_checklist(c.summary)),
    "relatorio_conformidade.md": ("RELATÓRIO DE CONFORMIDADE", lambda c, _: h.build_compliance_report(c.summary)),
    "minuta_peca.md": ("MINUTA", lambda c, _: h.build_piece_draft(c.summary)),
    "analise_juridica.md": ("ANÁLISE JURÍDICA", lambda c, _: h.build_legal_narrative_markdown(c.legal()[2])),
    "matriz_fato_prova_norma_pedido.md": ("MATRIZ FATO-PROVA-NORMA-PEDIDO",
                                          lambda c, _: h.build_fact_evidence_norm_request_markdown(c.legal()[1])),
}


def write_corpus_reports(output: Path, memory: dict[str, Any], required: set[str] | list[str] | tuple[str, ...],
                         *, task: str, mode: str, encoding: str = "utf-8") -> list[str]:
    """Rewrite the analytical Markdown reports over the whole corpus; returns the files written.

    With a single document the per-run reports already describe the case and are kept.
    """
    if len(memory.get("documents", [])) < 2:
        return []
    wanted = set(required)
    contexts: dict[str, _Context] = {}

    def context(document: dict[str, Any]) -> _Context:
        if document["sha256"] not in contexts:
            contexts[document["sha256"]] = _Context(document, task)
        return contexts[document["sha256"]]

    written = []
    if "cronologia.md" in wanted:
        (output / "cronologia.md").write_text(chronology(memory), encoding=encoding)
        written.append("cronologia.md")
    for name, (title, render) in REPORTS.items():
        if name in wanted:
            text = _per_document(memory, title, lambda document, render=render: render(context(document), mode))
            (output / name).write_text(text, encoding=encoding)
            written.append(name)
    return written


def report_omissions(report: str, memory: dict[str, Any]) -> list[str]:
    """Documents of the memory that a case-wide report does not mention by label or SHA prefix."""
    return [document_label(doc) for doc in memory.get("documents", [])
            if document_label(doc) not in report and doc["sha256"][:16] not in report]
