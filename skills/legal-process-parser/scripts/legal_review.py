"""Provider-neutral legal synthesis: validate references, then render authored work.

The host AI researches and interprets. This module checks its recorded evidence;
it cannot certify the truth of a fact or the correctness of a legal opinion.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import unicodedata
from collections import Counter
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

try:
    from .case_memory import atomic_bytes, atomic_json, atomic_text, identity
    from .readiness import normalize_findings, validate_findings, evaluate_readiness
    from .citation_check import check_citation, contains, prose_citation_gaps, quote_words
    from .evidence_coverage import coverage_findings, write_matrix
except ImportError:
    from case_memory import atomic_bytes, atomic_json, atomic_text, identity
    from readiness import normalize_findings, validate_findings, evaluate_readiness
    from citation_check import check_citation, contains, prose_citation_gaps, quote_words
    from evidence_coverage import coverage_findings, write_matrix

PROHIBITED = ("conforme documentação", "conforme documentos", "documento apresentado",
              "certidão analisada", "foi analisado", "a documentação demonstra",
              "a peça registra o seguinte", "a peça contém o seguinte")
PIECE_SECTIONS = {
    "inicial": ("enderecamento", "qualificacao", "fatos", "fundamentos", "pedidos", "provas", "valor_da_causa"),
    "contestacao": ("enderecamento", "qualificacao", "sintese", "impugnacao", "fundamentos", "pedidos"),
    "replica": ("enderecamento", "sintese", "impugnacao", "provas", "pedidos"),
    "pericia": ("enderecamento", "objeto", "analise_tecnica", "quesitos", "pedidos"),
    "recurso": ("enderecamento", "admissibilidade", "decisao_recorrida", "impugnacao", "pedidos"),
    "cumprimento": ("enderecamento", "titulo", "obrigacao", "demonstrativo", "pedidos"),
    "manifestacao": ("enderecamento", "objeto", "fundamentos", "pedidos"),
}


def fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold()) if unicodedata.category(c) != "Mn")


def unquoted_author_text(text: str) -> str:
    """Keep quotations and code samples out of checks on the author's voice."""
    text = re.sub(r"(?m)^\s*>.*$", " ", text)
    text = re.sub(r"```[\s\S]*?```", " ", text)
    text = re.sub(r"`[^`]*`", " ", text)
    for opening, closing in (('"', '"'), ("“", "”"), ("«", "»"), ("‘", "’")):
        text = re.sub(re.escape(opening) + r"[^\n]*?" + re.escape(closing), " ", text)
    return text


def style_findings(text: str, initial: bool = False) -> list[str]:
    # Exact source quotations are stored separately and never rewritten by lint.
    normalized = fold(unquoted_author_text(text))
    findings = [phrase for phrase in PROHIBITED if fold(phrase) in normalized]
    if initial:
        for pattern in (r"\b(?:o autor|a autora|os autores|as autoras|a parte autora|a parte|o requerente|a requerente)\s+(?:alega[m]?|sustenta[m]?|afirma[m]?)\b", r"\bsegundo (?:o autor|a autora|os autores|a parte autora)\b"):
            if re.search(pattern, normalized):
                findings.append("narrativa da própria parte com distanciamento")
    return findings


def official_url(url: str) -> bool:
    try:
        from .source_records import official_url as accepted_source
    except ImportError:
        from source_records import official_url as accepted_source
    return accepted_source(url)


def date_valid(value: str) -> bool:
    try:
        date.fromisoformat(value)
        return True
    except (ValueError, TypeError):
        return False


def collection(review: dict, name: str, errors: list[str]) -> list[dict]:
    value = review.get(name)
    if not isinstance(value, list) or any(not isinstance(item, dict) for item in value):
        errors.append(f"{name}: exige lista de objetos")
        return []
    ids = [item.get("id") for item in value]
    if any(not isinstance(i, str) or not i for i in ids) or len(ids) != len(set(str(i) for i in ids)):
        errors.append(f"{name}: IDs ausentes ou duplicados")
    return value


# Sections that narrate facts or the opponent's position; legal citations elsewhere need a linked norm.
NARRATIVE_SECTIONS = {"enderecamento", "qualificacao", "fatos", "sintese", "decisao_recorrida", "titulo", "objeto"}


def norm_citation_checks(review: dict) -> dict[str, dict]:
    """Structural check of each norm's quote against its own provision and version markers."""
    dates: dict[str, list[str]] = {}
    for row in review.get("normative_map", []) if isinstance(review.get("normative_map"), list) else []:
        if isinstance(row, dict):
            dates.setdefault(row.get("norm_id"), []).extend(
                d.get("date") for d in row.get("relevant_dates", []) if isinstance(d, dict))
    return {str(n.get("id")): check_citation(str(n.get("official_text", "")), str(n.get("provision", "")), str(n.get("quote", "")),
                                             fact_dates=dates.get(n.get("id"), []))
            for n in review.get("norms", []) if isinstance(n, dict)}


def validate_v3_links(review: dict, facts: set[str], norms: set[str], issues: set[str], requests: set[str], errors: list[str]) -> None:
    """Check cross-record links added by legal_review schema v3."""
    if review.get("schema_version") not in {"3.0", "4.0"}:
        return

    assessment = review.get("piece_assessment", {})
    if not isinstance(assessment, dict):
        errors.append("piece_assessment: objeto obrigatório na revisão v3")
        return

    def check_refs(owner: dict, field: str, known: set[str], label: str) -> None:
        values = owner.get(field, [])
        if not isinstance(values, list) or any(not isinstance(value, str) or value not in known for value in values):
            errors.append(f"{label}.{field}: referência inexistente")

    check_refs(assessment, "fact_ids", facts, "piece_assessment")
    check_refs(assessment, "norm_ids", norms, "piece_assessment")
    deadline = assessment.get("deadline", {})
    if isinstance(deadline, dict):
        check_refs(deadline, "fact_ids", facts, "piece_assessment.deadline")
        check_refs(deadline, "norm_ids", norms, "piece_assessment.deadline")
        if deadline.get("status") == "confirmed":
            if not date_valid(deadline.get("due_date")):
                errors.append("piece_assessment.deadline: prazo confirmado sem data válida")
            if not deadline.get("fact_ids") or not deadline.get("norm_ids"):
                errors.append("piece_assessment.deadline: prazo confirmado sem marco fático e regra vinculados")
        elif deadline.get("due_date") is not None:
            errors.append("piece_assessment.deadline: data só pode ser informada quando o prazo estiver confirmado")
    for check in assessment.get("admissibility_checks", []):
        if isinstance(check, dict):
            check_refs(check, "fact_ids", facts, "piece_assessment.admissibility_check")
            check_refs(check, "norm_ids", norms, "piece_assessment.admissibility_check")
            if check.get("status") == "satisfied" and (not check.get("fact_ids") or not check.get("norm_ids")):
                errors.append(f"piece_assessment: requisito {check.get('requirement')} sem fato e norma de suporte")
            if check.get("status") == "unsatisfied" and assessment.get("status") == "selected":
                errors.append(f"piece_assessment: requisito {check.get('requirement')} foi marcado não atendido, mas a medida continua selecionada")

    if assessment.get("status") == "selected" and not assessment.get("selected_piece"):
        errors.append("piece_assessment: medida selecionada sem nome específico")
    if assessment.get("status") == "selected" and (not assessment.get("fact_ids") or not assessment.get("norm_ids")):
        errors.append("piece_assessment: medida selecionada sem suporte fático e normativo")
    if assessment.get("status") == "no_immediate_action" and assessment.get("selected_piece"):
        errors.append("piece_assessment: medida imediata contradiz status no_immediate_action")
    if review.get("task") == "petition":
        drafted_type = assessment.get("drafted_piece_type")
        if drafted_type is not None and drafted_type != review.get("piece_type"):
            errors.append("piece_assessment.drafted_piece_type diverge de piece_type")
        if assessment.get("status") == "selected" and not drafted_type:
            errors.append("piece_assessment: minuta selecionada sem drafted_piece_type")
    elif assessment.get("drafted_piece_type") is not None:
        errors.append("piece_assessment.drafted_piece_type só se aplica a uma minuta solicitada")

    applications = collection(review, "norm_applications", errors)
    application_map = {str(item.get("id")): item for item in applications if item.get("id")}
    application_ids = set(application_map)
    issue_map = {str(item.get("id")): item for item in review.get("issues", [])
                 if isinstance(item, dict) and isinstance(item.get("id"), str)}
    request_map = {str(item.get("id")): item for item in review.get("requests", [])
                   if isinstance(item, dict) and isinstance(item.get("id"), str)}
    issue_applications: dict[str, list[dict]] = {issue_id: [] for issue_id in issues}
    for application in applications:
        issue_id = application.get("issue_id")
        if issue_id not in issues:
            errors.append(f"{application.get('id')}: issue_id inexistente")
            continue
        issue_applications[issue_id].append(application)
        norm_id = application.get("norm_id")
        issue_norm_ids = set(issue_map.get(issue_id, {}).get("norm_ids", []))
        if norm_id is None:
            if application.get("method") != "not_required":
                errors.append(f"{application.get('id')}: método de aplicação sem norm_id")
        elif norm_id not in norms:
            errors.append(f"{application.get('id')}: norm_id inexistente")
        elif norm_id not in issue_norm_ids:
            errors.append(f"{application.get('id')}: norma aplicada não está vinculada à mesma questão")
        if application.get("method") == "not_required":
            if norm_id is not None or application.get("result") != "no_other_regime":
                errors.append(f"{application.get('id')}: not_required exige norm_id nulo e result no_other_regime")
        elif application.get("result") == "no_other_regime":
            errors.append(f"{application.get('id')}: no_other_regime contradiz uma técnica normativa declarada")
        if application.get("method") == "rejected" and application.get("result") != "rejected":
            errors.append(f"{application.get('id')}: método rejeitado deve registrar result rejected")
        if application.get("method") == "analogy" and application.get("result") == "applied":
            if not application.get("similarities") or not application.get("differences"):
                errors.append(f"{application.get('id')}: analogia aplicada sem semelhanças e diferenças registradas")
    for issue_id, linked in issue_applications.items():
        if not linked:
            errors.append(f"{issue_id}: nenhuma técnica de aplicação normativa registrada")

    theses = collection(review, "theses", errors)
    issue_theses: dict[str, list[dict]] = {issue_id: [] for issue_id in issues}
    for thesis in theses:
        issue_id = thesis.get("issue_id")
        if issue_id not in issues:
            errors.append(f"{thesis.get('id')}: issue_id inexistente")
            continue
        issue_theses[issue_id].append(thesis)
        related_issue = issue_map.get(issue_id, {})
        for field in ("fact_ids", "norm_ids"):
            thesis_refs = thesis.get(field, [])
            issue_refs = set(related_issue.get(field, []))
            if isinstance(thesis_refs, list) and not set(thesis_refs) <= issue_refs:
                errors.append(f"{thesis.get('id')}: {field} da tese divergem dos vínculos da questão")
        check_refs(thesis, "fact_ids", facts, str(thesis.get("id")))
        check_refs(thesis, "norm_ids", norms, str(thesis.get("id")))
        check_refs(thesis, "request_ids", requests, str(thesis.get("id")))
        for request_id in thesis.get("request_ids", []):
            if request_id in request_map and issue_id not in request_map[request_id].get("issue_ids", []):
                errors.append(f"{thesis.get('id')}: pedido da tese não está vinculado à mesma questão")
        if thesis.get("characterization") != "not_advanced" and (not thesis.get("fact_ids") or not thesis.get("norm_ids")):
            errors.append(f"{thesis.get('id')}: tese proposta sem fatos e normas vinculados")
        linked_applications = thesis.get("norm_application_ids", [])
        check_refs(thesis, "norm_application_ids", application_ids, str(thesis.get("id")))
        linked_records = ([application_map[identifier] for identifier in linked_applications
                           if identifier in application_map]
                          if isinstance(linked_applications, list) else [])
        if thesis.get("characterization") != "not_advanced" and not linked_records:
            errors.append(f"{thesis.get('id')}: tese sem aplicação normativa vinculada")
        if any(app.get("issue_id") != issue_id for app in linked_records):
            errors.append(f"{thesis.get('id')}: aplicação normativa da tese pertence a outra questão")
        if any(app.get("norm_id") is not None and app.get("norm_id") not in thesis.get("norm_ids", [])
               for app in linked_records):
            errors.append(f"{thesis.get('id')}: norma da aplicação não está vinculada à tese")
        if thesis.get("characterization") not in {"not_advanced", "provisional"} and any(
            app.get("result") == "pending" for app in linked_records
        ):
            errors.append(f"{thesis.get('id')}: aplicação pendente só pode sustentar hipótese provisória, não tese consolidada ou concluída")
        if thesis.get("characterization") != "not_advanced" and any(
            application.get("result") == "rejected" for application in linked_records
        ):
            errors.append(f"{thesis.get('id')}: tese ativa depende de aplicação normativa rejeitada")
        if thesis.get("characterization") == "analogical_proposal":
            if not isinstance(linked_applications, list) or not any(
                app.get("issue_id") == issue_id and app.get("method") == "analogy"
                and app.get("result") in {"applied", "limited"}
                for app in linked_records
            ):
                errors.append(f"{thesis.get('id')}: tese analógica sem analogia sustentada na mesma questão")
        if thesis.get("characterization") == "not_advanced" and thesis.get("role") != "not_pursued":
            errors.append(f"{thesis.get('id')}: tese não avançada deve ter role not_pursued")
        if thesis.get("role") == "not_pursued" and thesis.get("characterization") != "not_advanced":
            errors.append(f"{thesis.get('id')}: role not_pursued exige characterization not_advanced")
    for issue_id, linked in issue_theses.items():
        if not linked:
            errors.append(f"{issue_id}: questão sem estratégia de teses registrada")


def request_support_errors(review: dict, issues: list[dict], requests: list[dict], known_facts: set[str]) -> list[str]:
    """Check a request's factual references against its recorded grounds."""
    def ids(row: dict, field: str) -> set[str]:
        values = row.get(field)
        return {value for value in values if isinstance(value, str)} if isinstance(values, list) else set()

    issue_facts = {issue["id"]: ids(issue, "fact_ids") for issue in issues if isinstance(issue.get("id"), str)}
    request_counts = Counter(issue_id for request in requests for issue_id in ids(request, "issue_ids"))
    requirement_facts: dict[str, set[str]] = {}
    thesis_facts: dict[tuple[str, str], set[str]] = {}
    if review.get("schema_version") in {"3.0", "4.0"}:
        for issue in issues:
            issue_id = issue.get("id")
            requirements = issue.get("requirements")
            if isinstance(issue_id, str) and isinstance(requirements, list):
                requirement_facts[issue_id] = {
                    fact_id
                    for requirement in requirements
                    if isinstance(requirement, dict)
                    for fact_id in ids(requirement, "fact_ids")
                }
        theses = review.get("theses")
        if isinstance(theses, list):
            for thesis in theses:
                if not isinstance(thesis, dict) or not isinstance(thesis.get("issue_id"), str):
                    continue
                for request_id in ids(thesis, "request_ids"):
                    thesis_facts.setdefault((request_id, thesis["issue_id"]), set()).update(ids(thesis, "fact_ids"))

    errors = []
    for request in requests:
        request_id = request.get("id")
        linked_issues = ids(request, "issue_ids")
        if not isinstance(request_id, str) or not linked_issues or not linked_issues <= issue_facts.keys():
            continue
        supported_facts: set[str] = set()
        for issue_id in linked_issues:
            broad_scope = issue_facts[issue_id]
            requirements = requirement_facts.get(issue_id, set())
            grounds = thesis_facts.get((request_id, issue_id), set())
            # The issue's requirements also belong to this request when it does not share the issue.
            if request_counts[issue_id] == 1:
                grounds = grounds | requirements
            grounds = grounds or requirements or broad_scope
            supported_facts.update(broad_scope & grounds)
        unsupported = sorted((ids(request, "fact_ids") & known_facts) - supported_facts)
        if unsupported:
            errors.append(f"{request_id}: fatos/provas sem vínculo com os fundamentos do pedido: {', '.join(unsupported)}")
    return errors


def validate_review(review: dict, memory: dict) -> list[str]:
    errors: list[str] = []
    if not isinstance(review, dict):
        return ["A revisão deve ser objeto JSON"]
    v3_fields = {"piece_assessment", "norm_applications", "theses"}
    if v3_fields.intersection(review) and review.get("schema_version") not in {"3.0", "4.0"}:
        errors.append("schema_version 3.0 ou 4.0 obrigatório quando a revisão contém campos v3")
    if review.get("schema_version") in {"3.0", "4.0"} and not v3_fields <= review.keys():
        errors.append("Revisão v3 exige piece_assessment, norm_applications e theses")
    if review.get("corpus_revision") != memory.get("corpus_revision"):
        errors.append("Revisão desatualizada: corpus_revision difere dos uploads atuais")
    task = review.get("task")
    if task not in {"analyze", "petition", "audit"}:
        errors.append("task: analyze, petition ou audit obrigatório")
    strategy = review.get("strategy", {})
    if not isinstance(strategy, dict):
        return errors + ["strategy deve ser objeto"]
    for key in ("objective", "jurisdiction", "domain", "phase"):
        if not isinstance(strategy.get(key), str) or not strategy[key].strip():
            errors.append(f"strategy.{key}: ausente")
    if task == "petition" and not strategy.get("represented_party"):
        errors.append("Parte representada indispensável para a peça")
    facts = collection(review, "facts", errors)
    norms = collection(review, "norms", errors)
    issues = collection(review, "issues", errors)
    requests = collection(review, "requests", errors)
    paragraphs = collection(review, "paragraphs", errors)
    clients = collection(review, "client_records", errors)
    findings = normalize_findings(review)
    errors.extend(validate_findings(findings, review, memory))
    issue_readiness = {i["id"]: i["analysis_status"] for i in evaluate_readiness(review, memory, findings)["issue_statuses"]}
    pages = {(d["sha256"], p["pdf_page"]): p for d in memory["documents"] for p in d["pages"]}
    expected_pages = {f"{sha}:{number}" for sha, number in pages}
    checked = review.get("reviewed_pages", [])
    if not isinstance(checked, list) or set(str(x) for x in checked) != expected_pages or len(checked) != len(expected_pages):
        errors.append("reviewed_pages não corresponde a todas as páginas do corpus")
    relations = review.get("related_processes_reason", "")
    process_ids = {d.get("process_id") for d in memory["documents"] if d.get("process_id") and re.fullmatch(r"\d{7}-\d{2}\.\d{4}\.\d\.\d{2}\.\d{4}", d["process_id"])}
    if len(process_ids) > 1 and not relations:
        errors.append("Processos distintos exigem justificativa de relação")
    fact_ids = {f.get("id") for f in facts}
    norm_ids = {n.get("id") for n in norms}
    issue_ids = {i.get("id") for i in issues}
    request_ids = {r.get("id") for r in requests}
    client_map = {c.get("id"): c for c in clients}
    received_clients = {c["id"]: c for c in memory.get("client_records", [])}
    if received_clients:
        if set(client_map) != set(received_clients):
            errors.append("client_records não corresponde aos relatos recebidos e preservados")
        for cid, original in received_clients.items():
            if any(client_map.get(cid, {}).get(key) != original.get(key) for key in ("text", "conversation_reference", "supersedes")):
                errors.append(cid + ": relato recebido alterado na revisão; registrar retificação preservada")

    def refs(item: dict, field: str, known: set, required: bool = True) -> None:
        values = item.get(field, [])
        if not isinstance(values, list) or any(not isinstance(v, str) or v not in known for v in values) or (required and not values):
            errors.append(f"{item.get('id')}: {field} ausentes ou não resolvidos")

    for fact in facts:
        if not fact.get("text") or fact.get("nature") not in {"fato", "alegacao", "prova", "decisao", "inferencia", "lacuna"}:
            errors.append(f"{fact.get('id')}: texto ou natureza inválidos")
        if fact.get("origin") == "client":
            client = client_map.get(fact.get("client_record_id"), {})
            if not client.get("text") or not client.get("conversation_reference") or not fact.get("evidence_needed"):
                errors.append(f"{fact.get('id')}: relato do cliente sem registro/prova necessária")
        if fact.get("origin") == "document" or fact.get("sources"):
            sources = fact.get("sources", [])
            if not isinstance(sources, list) or not sources:
                errors.append(f"{fact.get('id')}: fontes ausentes")
                continue
            for source in sources:
                if not isinstance(source, dict):
                    errors.append(f"{fact.get('id')}: fonte inválida")
                    continue
                page = pages.get((source.get("source_sha256"), source.get("pdf_page")))
                quote = source.get("quote")
                if not page or source.get("document_id") != page.get("document_id"):
                    errors.append(f"{fact.get('id')}: arquivo/página/document_id não resolvido")
                    continue
                searchable = page["text"]
                if source.get("image_id"):
                    images = [v for v in page.get("visuals", []) if v.get("image_id") == source["image_id"]]
                    searchable = "\n".join(v.get("semantic_description", "") for v in images)
                elif source.get("layer") == "vision":
                    searchable = page.get("vision", {}).get("description", "") + "\n" + page.get("vision", {}).get("transcription", "")
                if not isinstance(quote, str) or not quote.strip() or quote not in searchable:
                    errors.append(f"{fact.get('id')}: trecho não encontrado na fonte indicada")
        elif fact.get("origin") not in {"client", "document"}:
            errors.append(f"{fact.get('id')}: origin deve ser client ou document")
    for norm in norms:
        if not official_url(str(norm.get("url", ""))):
            errors.append(f"{norm.get('id')}: URL oficial HTTPS necessária")
        for field in ("title", "provision", "quote", "official_text", "temporal_analysis", "jurisdiction", "hierarchy", "case_fit", "reviewed_by"):
            if not isinstance(norm.get(field), str) or not norm[field].strip():
                errors.append(f"{norm.get('id')}: {field} ausente")
        if norm.get("quote") and not contains(norm.get("official_text", ""), norm["quote"]):
            errors.append(f"{norm.get('id')}: citação não pertence ao texto oficial registrado")
        if review.get("schema_version") == "4.0" and isinstance(norm.get("quote"), str) and norm["quote"].strip() and quote_words(norm["quote"]) < 3:
            errors.append(f"{norm.get('id')}: trecho com menos de três palavras não sustenta a norma")
    if review.get("schema_version") == "4.0":
        for nid, check in norm_citation_checks(review).items():
            errors.extend(f"{nid}: {f['message']}" for f in check["findings"]
                          if f["severity"] == "blocking" and f["code"] not in {"quote_not_in_source", "quote_too_short"})
        if not date_valid(norm.get("accessed_on")) or norm.get("status") not in {"verified", "observed"}:
            errors.append(f"{norm.get('id')}: conferência individual pendente")
        if norm.get("kind") == "precedent":
            for field in ("court", "case_number", "decision_date", "holding", "binding_status", "distinguishing", "current_status"):
                if not norm.get(field):
                    errors.append(f"{norm.get('id')}: precedente sem {field}")
    if not issues:
        errors.append("Nenhuma questão jurídica fundamentada")
    for issue in issues:
        issue_blocked = issue_readiness.get(issue.get("id")) == "undetermined"
        refs(issue, "fact_ids", fact_ids, required=not issue_blocked)
        refs(issue, "norm_ids", norm_ids, required=not issue_blocked)
        refs(issue, "request_ids", request_ids, required=False)
        for field in ("question", "subsumption", "counterargument", "response", "conclusion", "evidence_assessment"):
            if not issue.get(field):
                errors.append(f"{issue.get('id')}: {field} ausente")
        requirements = issue.get("requirements", [])
        if not isinstance(requirements, list) or not requirements:
            errors.append(f"{issue.get('id')}: análise requisito por requisito ausente")
        else:
            for requirement in requirements:
                if not isinstance(requirement, dict) or not requirement.get("rule") or requirement.get("assessment") not in {"supported", "disputed", "missing"} or not requirement.get("reason"):
                    errors.append(f"{issue.get('id')}: requisito inválido")
                else:
                    refs(requirement, "fact_ids", fact_ids, required=requirement.get("assessment") != "missing")
    for request in requests:
        refs(request, "issue_ids", issue_ids)
        refs(request, "fact_ids", fact_ids)
        if request.get("origin") not in {"existing", "user", "proposed"} or not request.get("text") or not request.get("compatibility"):
            errors.append(f"{request.get('id')}: pedido sem origem, texto ou compatibilidade")
    errors.extend(request_support_errors(review, issues, requests, fact_ids))
    validate_v3_links(review, fact_ids, norm_ids, issue_ids, request_ids, errors)
    if not facts or not paragraphs:
        errors.append("Fatos e redação substantiva são necessários")
    piece_type = review.get("piece_type")
    if task == "petition":
        if piece_type not in PIECE_SECTIONS:
            errors.append("piece_type inválido")
        else:
            sections = {p.get("section") for p in paragraphs}
            errors.extend(f"Seção obrigatória ausente: {s}" for s in PIECE_SECTIONS[piece_type] if s not in sections)
        if not requests:
            errors.append("Peça sem pedidos")
    for paragraph in paragraphs:
        text = paragraph.get("text", "")
        if not isinstance(text, str) or not text.strip():
            errors.append(f"{paragraph.get('id')}: parágrafo vazio")
            continue
        if style_findings(text, initial=piece_type == "inicial" and paragraph.get("section") == "fatos"):
            errors.append(f"{paragraph.get('id')}: formulação incompatível com a voz jurídica")
        refs(paragraph, "fact_ids", fact_ids, required=paragraph.get("section") == "fatos")
        refs(paragraph, "norm_ids", norm_ids, required=False)
        refs(paragraph, "issue_ids", issue_ids, required=False)
        refs(paragraph, "request_ids", request_ids, required=paragraph.get("section") == "pedidos")
        if paragraph.get("section") == "fundamentos" and not paragraph.get("issue_ids"):
            errors.append(f"{paragraph.get('id')}: fundamento sem questão jurídica")
        if review.get("schema_version") == "4.0" and paragraph.get("section") not in NARRATIVE_SECTIONS:
            linked = [n for n in norms if n.get("id") in set(paragraph.get("norm_ids", []) or [])]
            missing = prose_citation_gaps(text, linked)
            if missing:
                errors.append(f"{paragraph.get('id')}: citação jurídica sem norma conferida vinculada ao parágrafo: "
                              + ", ".join(m["label"] for m in missing))
    represented_requests = {r for p in paragraphs for r in p.get("request_ids", [])}
    if task == "petition" and not request_ids <= represented_requests:
        errors.append("Pedidos estruturados ausentes da redação")
    represented_issues = {i for p in paragraphs for i in p.get("issue_ids", [])}
    if not {iid for iid in issue_ids if issue_readiness.get(iid) != "undetermined"} <= represented_issues:
        errors.append("Questões estruturadas ausentes da redação")
    if piece_type == "recurso":
        grounds = review.get("decision_grounds", [])
        if not grounds or any(not isinstance(g, dict) or not g.get("source_fact_id") in fact_ids or not g.get("response_issue_id") in issue_ids for g in grounds):
            errors.append("Recurso sem correspondência entre fundamentos da decisão e impugnações")
    for conflict in review.get("conflicts", []):
        if not isinstance(conflict, dict) or not conflict.get("treatment"):
            errors.append("Conflito sem tratamento explícito")
        else:
            refs(conflict, "fact_ids", fact_ids)
    closure = review.get("research_closure", {})
    if not isinstance(closure, dict) or not closure.get("searched_topics") or not closure.get("stop_reason"):
        errors.append("Pesquisa sem tópicos examinados e critério de encerramento")
    if not isinstance(review.get("unresolved"), list) or review.get("unresolved"):
        errors.append("Pendências jurídicas impedem conclusão final")
    try:
        from .review_integrity import check_support
    except ImportError:
        from review_integrity import check_support
    try:
        from .piece_validation import validate_piece
    except ImportError:
        try:
            from piece_validation import validate_piece
        except ImportError:
            validate_piece = None
    if validate_piece:
        errors.extend(validate_findings(normalize_findings({"findings": validate_piece(review, memory)}), review, memory))
    try:
        from .precision_validation import validate_precision
    except ImportError:
        from precision_validation import validate_precision
    return list(dict.fromkeys(errors + check_numbers(review) + check_support(review, memory) + validate_precision(review, memory)))


def check_numbers(review: dict) -> list[str]:
    errors = []
    for calculation in review.get("calculations", []):
        try:
            operands = calculation["operands"]
            if not operands or any(not x.get("source_fact_id") in {f["id"] for f in review["facts"]} for x in operands):
                raise ValueError("Operandos sem fonte")
            values = [Decimal(x["value"]) for x in operands]
            if not all(v.is_finite() for v in values):
                raise ValueError("Valor não finito")
            if calculation["operation"] == "sum":
                result = sum(values, Decimal(0))
            elif calculation["operation"] == "subtract" and len(values) == 2:
                result = values[0] - values[1]
            else:
                raise ValueError("Operação não suportada")
            if result != Decimal(calculation["result"]):
                errors.append(f"Cálculo divergente: {calculation.get('id')}")
        except (KeyError, TypeError, ValueError, InvalidOperation):
            errors.append("Cálculo sem premissas/operandos válidos; não executado")
    for period in review.get("periods", []):
        try:
            if not period.get("source_fact_ids") or not set(period["source_fact_ids"]) <= {f["id"] for f in review["facts"]}:
                raise ValueError("Período sem fonte")
            if date.fromisoformat(period["start"]) > date.fromisoformat(period["end"]):
                errors.append(f"Período invertido: {period.get('id')}")
        except (KeyError, TypeError, ValueError):
            errors.append("Período sem datas ISO ou fontes válidas")
    return errors


def render_review(review: dict, assessment: dict | None = None, findings: list[dict] | None = None,
                  memory: dict | None = None) -> str:
    partial = bool(assessment and (assessment.get("draft_status") == "partial" if review.get("task") == "petition"
                                   else assessment.get("execution_status") == "partial"))
    lines = ["# " + review.get("title", "Análise jurídica"), "", "RASCUNHO — NÃO PROTOCOLAR.", ""]
    if partial:
        lines.extend(["MINUTA PARCIAL — questões pendentes identificadas ao final; não utilizar como peça integral.", ""])
    facts = {f["id"]: f for f in review["facts"]}
    norms = {n["id"]: n for n in review["norms"]}
    documents = {d["sha256"]: d for d in (memory or {}).get("documents", [])}
    visible_ids = set(assessment["visible_paragraph_ids"]) if assessment else None
    section = None
    for paragraph in review["paragraphs"]:
        if visible_ids is not None and paragraph.get("id") not in visible_ids:
            continue
        if paragraph.get("section") != section:
            section = paragraph.get("section")
            lines.extend(["## " + str(section).replace("_", " ").capitalize(), ""])
        lines.extend([paragraph["text"], ""])
        citations = []
        for fact_id in paragraph.get("fact_ids", []):
            fact = facts[fact_id]
            for source in fact.get("sources", []):
                document = documents.get(source.get("source_sha256"), {})
                page_label = "PDF p." if document.get("page_unit", "pdf_page") == "pdf_page" else "segmento lógico"
                label = f"{source.get('piece', 'Fonte')} — {page_label} {source['pdf_page']}"
                filename = Path(str(document.get("name") or source.get("file") or "fonte identificada no índice")).name
                label += f" — {filename}"
                if source.get("court_page") is not None:
                    label += f" — fl. {source['court_page']}"
                if source.get("image_id"):
                    label += " — imagem descrita no índice visual"
                citations.append(label)
        citations += [f"[{norms[n]['title']} — {norms[n]['provision']}]({norms[n]['url']})" for n in paragraph.get("norm_ids", [])]
        if citations:
            lines.extend(["Fontes: " + "; ".join(dict.fromkeys(citations)) + ".", ""])
    if partial:
        issue_state = {item["id"]: item["analysis_status"] for item in assessment["issue_statuses"]}
        pending = [f for f in (findings or []) if f.get("status") != "resolved" and f.get("delivery_effect") != "none"]
        lines.extend(["## Limitações e providências", ""])
        for issue in review.get("issues", []):
            if issue_state.get(issue["id"]) != "concluded":
                lines.extend([f"- {issue['question']} — {issue_state[issue['id']]}", ""])
        for finding in pending:
            lines.extend([f"- {finding['description']} Ação: {finding['required_action']}", ""])
    return "\n".join(lines)


def mark_previous_deliverables_stale(output: Path, review_sha256: str, reason: str | None = None) -> list[dict[str, str]]:
    """Keep every prior analysis/petition draft recoverable and visibly stale."""
    names = ("minuta_peca.md", "analise_juridica.md", "analise_trabalhista.md", "memoria_calculo_trabalhista.md",
             "desenvolvimento_trabalhista.md", "conciliacao_trabalhista.md", "contrato_provas_impactos.md")
    manifest_path = output / "manifest.json"
    previous_paths: dict[str, str] = {}
    if manifest_path.is_file():
        try:
            previous = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            previous = {}
        entries = previous.get("superseded_deliverables", [])
        if isinstance(entries, list):
            previous_paths.update({Path(item["path"]).name: item["path"]
                                   for item in entries if isinstance(item, dict) and isinstance(item.get("path"), str)})
        legacy = previous.get("superseded_deliverable")
        if isinstance(legacy, dict) and isinstance(legacy.get("path"), str):
            previous_paths.setdefault(Path(legacy["path"]).name, legacy["path"])

    stale: list[dict[str, str]] = []
    for name in names:
        path = output / name
        if not path.is_file():
            continue
        original = path.read_bytes()
        text = original.decode("utf-8-sig")
        if text.startswith("> **ENTREGA ANTERIOR"):
            archive_path = previous_paths.get(name)
            if not archive_path:
                continue
            archived = output / archive_path
            digest = archived.parent.name if archived.parent.name else hashlib.sha256(original).hexdigest()
        else:
            digest = hashlib.sha256(original).hexdigest()
            archived = output / "legal_reviews" / "superseded" / digest / name
            if not archived.exists():
                atomic_bytes(archived, original)
            note = reason or "A revisão atual não passou nos controles; consulte legal_review_validation.json e quality_gate.md."
            banner = (f"> **ENTREGA ANTERIOR — NÃO UTILIZAR.** {note}\n"
                      f"> Referência de atualização: {review_sha256}.\n\n---\n\n")
            atomic_text(path, banner + text)
        stale.append({"path": archived.relative_to(output).as_posix(), "sha256": digest})
    return stale


def finalize(output: Path, review_path: Path) -> dict:
    memory = json.loads((output / "case_memory.json").read_text(encoding="utf-8-sig"))
    try:
        review = json.loads(review_path.read_text(encoding="utf-8-sig"))
    except (ValueError, OSError) as exc:
        try:
            rejected_bytes = review_path.read_bytes()
        except OSError:
            rejected_bytes = b""
        review_sha = hashlib.sha256(rejected_bytes).hexdigest()
        errors = [f"Revisão não carregada: {exc}"]
        report = {
            "schema_version": "2.0", "status": "review_required", "errors": errors,
            "corpus_revision": memory.get("corpus_revision"), "review_sha256": review_sha,
            "scope": "revisão inválida/não carregada; mérito não avaliado", "findings": [],
            "source_checks": {}, "issue_statuses": [], "technical_status": "failed",
            "substantive_status": "professional_review_required", "analysis_status": "undetermined",
            "draft_status": "blocked", "execution_status": "failed",
            "professional_review_status": "not_recorded", "can_issue_final_legal_conclusion": False,
        }
        atomic_json(output / "legal_review_validation.json", report)
        atomic_json(output / "quality_gate.json", {
            "schema_version": "2.0", "task": "analyze", "status": "review_required",
            "can_describe_corpus": False, "can_issue_final_legal_conclusion": False,
            "legal_status": "professional_review_required", "errors": errors,
            "blocking_gates": ["legal_review"],
            "gates": {
                "legal_verification": {"status": "review_required"},
                "official_source_integrity": {"status": "review_required"},
                "legal_applicability": {"status": "not_machine_verified"},
            },
        })
        atomic_text(output / "quality_gate.md", "# REVISÃO PENDENTE\n\n- " + errors[0])
        stale_deliverables = mark_previous_deliverables_stale(output, review_sha)
        manifest_path = output / "manifest.json"
        if manifest_path.is_file():
            manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
            manifest["legal_review"] = report
            manifest["authorial_deliverable_status"] = "invalid_current_review"
            if stale_deliverables:
                manifest["superseded_deliverables"] = stale_deliverables
                manifest["superseded_deliverable"] = stale_deliverables[0]
            else:
                manifest.pop("superseded_deliverables", None)
                manifest.pop("superseded_deliverable", None)
            manifest["quality_gate"] = json.loads((output / "quality_gate.json").read_text(encoding="utf-8"))
            generated = ["matriz_cobertura_probatoria.json", "matriz_cobertura_probatoria.md", "legal_review_validation.json", "quality_gate.json", "quality_gate.md"]
            manifest["generated_files"] = list(dict.fromkeys(manifest.get("generated_files", []) + generated))
            manifest["generated_files"] = list(dict.fromkeys(manifest["generated_files"] + [item["path"] for item in stale_deliverables]))
            try:
                from .helpers import sha256_file, write_process_bundle
            except ImportError:
                from helpers import sha256_file, write_process_bundle
            manifest["artifact_hashes"] = {
                name: sha256_file(output / name) for name in manifest["generated_files"]
                if name not in {"manifest.json", "processo_completo.zip"} and (output / name).is_file()
            }
            atomic_json(manifest_path, manifest)
            write_process_bundle(output)
        return report
    source_checks = {}
    source_findings = []
    piece_findings = []
    legacy_changed: set[str] = set()
    contract_valid = False
    try:
        try:
            from .contracts import validate_contract
            from .source_records import inspect_norm_source
            from .piece_validation import validate_piece
            from .labor_analysis import labor_findings
        except ImportError:
            from contracts import validate_contract
            from source_records import inspect_norm_source
            from piece_validation import validate_piece
            from labor_analysis import labor_findings
        errors = validate_contract(review, "legal_review.schema.json")
        contract_valid = not errors
        if not errors:
            errors = validate_review(review, memory)
            try:
                from .precision_validation import validate_precision
            except ImportError:
                from precision_validation import validate_precision
            errors.extend(validate_precision(review, memory, output))
            piece_findings = validate_piece(review, memory)
            piece_findings.extend(labor_findings(review))
            if review.get("response_policy") == "per_response":
                try:
                    from .response_research import response_findings
                except ImportError:
                    from response_research import response_findings
                piece_findings.extend(response_findings(review, output))
        if contract_valid and review.get("schema_version") != "4.0":
            try:
                from .research_memory import changed_authorities
            except ImportError:
                from research_memory import changed_authorities
            legacy_changed = set(changed_authorities(review, output))
        citation_checks = norm_citation_checks(review) if contract_valid and review.get("schema_version") == "4.0" else {}
        if contract_valid and review.get("schema_version") == "4.0" and review.get("response_policy") != "per_response":
            source_findings.append({
                "code": "RESPONSE_RESEARCH_NOT_BOUND", "category": "legal", "severity": "material",
                "scope": "execution", "target_ids": [],
                "description": "Revisão v4 sem vínculo de consulta oficial nova por resposta (response_policy diferente de per_response).",
                "impact": "Fundamentos podem refletir pesquisa anterior; a entrega não demonstra conferência atual de cada fonte.",
                "delivery_effect": "none",
                "required_action": "Para resposta substancial, registrar response_research com consulta nova vinculada ao conteúdo.",
            })
        for norm in review.get("norms", []) if contract_valid else []:
            if not isinstance(norm, dict):
                continue
            check = inspect_norm_source(norm, output)
            source_checks[str(norm.get("id"))] = check
            if review.get("schema_version") != "4.0":
                if norm.get("id") in legacy_changed and not norm.get("source_change_treatment"):
                    errors.append(f"{norm.get('id')}: fonte legada mudou; comparar a versão consultada ou migrar para revisão v4")
            errors.extend(f"{norm.get('id')}: {item}" for item in check["errors"])
            structural = citation_checks.get(str(norm.get("id")), {})
            notes = [f["message"] for f in structural.get("findings", []) if f["severity"] == "qualifying"]
            if notes:
                source_findings.append({
                    "code": "NORM_VERSION_ATTENTION", "category": "legal", "severity": "material",
                    "scope": "norm", "target_ids": [norm.get("id")],
                    "description": "Fonte oficial registra marca de versão, revogação, controle ou situação: " + " | ".join(dict.fromkeys(notes)),
                    "impact": "A conclusão depende da versão aplicável à época dos fatos e da situação atual da fonte.",
                    "delivery_effect": "qualifies_conclusion",
                    "required_action": "Registrar a análise intertemporal ou a situação atual no normative_map e na fundamentação.",
                })
            if check["evidence_level"] == "verified_http" and norm.get("status") != "verified":
                errors.append(f"{norm.get('id')}: captura HTTP íntegra exige status verified")
            if check["evidence_level"] == "self_recorded_unverified":
                if norm.get("status") != "observed":
                    errors.append(f"{norm.get('id')}: observação de navegador exige status observed")
                source_findings.append({
                    "code": "BROWSER_SOURCE_UNATTESTED", "category": "legal", "severity": "material",
                    "scope": "norm", "target_ids": [norm.get("id")],
                    "description": "Consulta por navegador registrada pela IA sem atestado independente da ferramenta.",
                    "impact": "A fonte sustenta rascunho qualificado; verificar referência e contexto antes de tratar como fonte conferida.",
                    "delivery_effect": "qualifies_conclusion",
                    "required_action": "Conferir a referência da navegação e a passagem oficial pertinente.",
                })
    except (TypeError, KeyError, AttributeError, ValueError):
        errors = ["Estrutura de revisão inválida; confira o contrato antes de entregar"]
        contract_valid = False
    safe_review = review if isinstance(review, dict) else {}
    # Strict evidence coverage: omissions block; documented gaps qualify dependent issues only.
    evidence_matrix = write_matrix(output, memory)
    coverage_errors, coverage_derived = coverage_findings(evidence_matrix, memory, safe_review)
    findings = normalize_findings(safe_review, source_findings + piece_findings + coverage_derived) if contract_valid else []
    if contract_valid:
        errors.extend(validate_findings(findings, safe_review, memory))
    errors = list(dict.fromkeys(errors))
    assessment = evaluate_readiness(safe_review, memory, findings) if contract_valid else {
        "issue_statuses": [], "analysis_status": "undetermined", "draft_status": "blocked",
        "execution_status": "failed", "global_block": True, "visible_paragraph_ids": [],
    }
    full_coverage = bool(memory["documents"] or memory.get("client_records")) and not coverage_errors
    if not (memory["documents"] or memory.get("client_records")):
        errors.append("Corpus com cobertura incompleta: resolver camadas pendentes")
    errors.extend(coverage_errors)
    blocked = assessment["global_block"] or assessment["analysis_status"] == "undetermined"
    partial = assessment["execution_status"] == "partial"
    report_status = "review_required" if errors or blocked else ("partial_for_professional_review" if partial else "ready_for_professional_review")
    report = {"schema_version": "2.0", "status": report_status, "errors": errors,
              "corpus_revision": memory["corpus_revision"], "review_sha256": identity(review),
              "scope": "consistência estrutural e rastreabilidade; mérito depende da revisão jurídica",
              "response_policy": review.get("response_policy", "legacy_not_per_response"),
              "findings": findings, "source_checks": source_checks, "issue_statuses": assessment["issue_statuses"],
              "evidence_coverage": {"status": evidence_matrix["status"], "counts": evidence_matrix["counts"],
                                    "line": evidence_matrix["reconference_line"], "path": "matriz_cobertura_probatoria.md"}}
    report.update(technical_status="failed" if errors else "passed", substantive_status="professional_review_required",
                  analysis_status="undetermined" if errors else assessment["analysis_status"],
                  draft_status="blocked" if errors else assessment["draft_status"],
                  execution_status="failed" if errors else assessment["execution_status"],
                  professional_review_status="not_recorded", can_issue_final_legal_conclusion=False)
    report["review_contract_version"] = safe_review.get("schema_version", "legacy")
    report["precision_status"] = ("declared_consistency_checked_not_semantic_certification"
                                  if contract_valid and safe_review.get("schema_version") == "4.0" else "legacy_controls_only")
    report["research_revision"] = safe_review.get("research_revision")
    report["drafting_statuses"] = assessment.get("drafting_statuses", [])
    report["document_availability"] = assessment.get("document_availability")
    receipt_dir = output / "legal_reviews" / identity(review)
    atomic_json(receipt_dir / "review.json", review)
    atomic_json(receipt_dir / "validation.json", report)
    atomic_json(output / "legal_review_validation.json", report)
    if contract_valid:
        try:
            from .legal_index import build_legal_index
        except ImportError:
            from legal_index import build_legal_index
        # Index the last accepted review when this candidate is rejected.
        if not errors and not blocked:
            build_legal_index(output, memory, review)
    # Never overwrite a deliverable with an invalid or stale review.
    stale_deliverables: list[dict[str, str]] = []
    source_integrity = "review_required"
    if source_checks:
        if any(check.get("errors") for check in source_checks.values()):
            source_integrity = "failed"
        elif all(check.get("evidence_level") == "verified_http" for check in source_checks.values()):
            source_integrity = "passed"
        else:
            source_integrity = "qualified"
    if not errors and not blocked:
        previous_review_path = output / "legal_review.json"
        previous_review = json.loads(previous_review_path.read_text(encoding="utf-8")) if previous_review_path.is_file() else None
        for name in ("minuta_peca.md", "analise_juridica.md", "analise_trabalhista.md", "desenvolvimento_trabalhista.md",
                     "conciliacao_trabalhista.json", "conciliacao_trabalhista.md", "contrato_provas_impactos.json", "contrato_provas_impactos.md", "fundamentacao_estrategica.md"):
            previous_file = output / name
            if previous_file.is_file():
                prior = previous_file.read_bytes()
                digest = hashlib.sha256(prior).hexdigest()
                atomic_bytes(output / "legal_reviews" / "history" / digest / name, prior)
        text = render_review(review, assessment, findings, memory)
        atomic_text(receipt_dir / "entrega.md", text)
        atomic_text(output / ("minuta_peca.md" if review["task"] == "petition" else "analise_juridica.md"), text)
        atomic_json(output / "ficha_estrategica.json", review["strategy"])
        atomic_json(output / "legal_review.json", review)
        if review.get("labor_review"):
            try:
                from .labor_analysis import labor_markdown
                from .labor_calculations import compute_calculations, store_calculation
            except ImportError:
                from labor_analysis import labor_markdown
                from labor_calculations import compute_calculations, store_calculation
            atomic_text(output / "analise_trabalhista.md", labor_markdown(review))
            try:
                from .labor_case_state import case_state, state_markdown
            except ImportError:
                from labor_case_state import case_state, state_markdown
            event_path = output / "intake_events.json"
            events = json.loads(event_path.read_text(encoding="utf-8")) if event_path.is_file() else None
            state = case_state(review, previous=previous_review, events=events)
            atomic_json(output / "contrato_provas_impactos.json", state)
            atomic_text(output / "contrato_provas_impactos.md", state_markdown(state))
            if review["labor_review"].get("workflow"):
                try:
                    from .labor_workflow import workflow_markdown
                    from .labor_ledger import apportion_workdays, ledger_markdown
                except ImportError:
                    from labor_workflow import workflow_markdown
                    from labor_ledger import apportion_workdays, ledger_markdown
                workflow = review["labor_review"]["workflow"]
                atomic_text(output / "desenvolvimento_trabalhista.md", workflow_markdown(review))
                if workflow.get("ledger"):
                    ledger = apportion_workdays(workflow["ledger"])
                    atomic_json(output / "conciliacao_trabalhista.json", ledger)
                    atomic_text(output / "conciliacao_trabalhista.md", ledger_markdown(ledger))
            if review["labor_review"].get("calculation_set"):
                result = compute_calculations(review["labor_review"]["calculation_set"])
                result["research_revision"] = review.get("research_revision")
                result["legal_review_revision"] = identity(review)
                store_calculation(output,result)
        base_path = output / "legal_basis.json"
        if base_path.exists():
            basis = json.loads(base_path.read_text(encoding="utf-8-sig"))
            basis["candidate_history"] = basis.get("candidate_history", []) + basis.get("legal_sources", [])
            basis["legal_sources"] = [{**n, "name": n["title"], "reference": n["provision"],
                                       "verification_status": source_checks.get(n["id"], {}).get("evidence_level", "invalid")} for n in review["norms"]]
            levels = [v.get("evidence_level") for v in source_checks.values()]
            basis["verification"] = {"status": "capture_integrity_ok" if levels and all(v == "verified_http" for v in levels) else ("qualified" if levels else "no_sources"),
                                     "meaning": "Integridade técnica das capturas; não certifica vigência, incidência ou mérito.",
                                     "review_sha256": report["review_sha256"]}
            atomic_json(base_path, basis)
        gate_status = "partial" if partial else "passed"
        quality_gate = {
            "schema_version": "2.0", "task": review["task"], "status": gate_status,
            "blocking_gates": [f"finding:{f['id']}" for f in findings if f.get("status") != "resolved" and f.get("delivery_effect") in {"blocks_issue", "blocks_assertion"}],
            "can_describe_corpus": True, "can_issue_final_legal_conclusion": False,
            "rules": ["Validação técnica não certifica mérito; minuta exige revisão profissional."],
            "substantive_status": "professional_review_required",
            "scope": report["scope"], "review_sha256": report["review_sha256"],
            "gates": {**{name: {"status": "passed"} for name in ("coverage", "provenance", "narrative_style", "issue_request_consistency")},
                      "evidence_coverage": {"status": "passed" if evidence_matrix["status"] == "complete" else "partial",
                                            "state": evidence_matrix["status"], "line": evidence_matrix["reconference_line"],
                                            "path": "matriz_cobertura_probatoria.md"}},
            "legal_status": "professional_review_required",
            "findings": findings, "issue_statuses": assessment["issue_statuses"],
            "execution_status": report["execution_status"], "technical_status": report["technical_status"],
            "analysis_status": report["analysis_status"], "draft_status": report["draft_status"],
            "professional_review_status": report["professional_review_status"],
        }
        quality_gate["gates"]["official_source_integrity"] = {
            "status": source_integrity,
            "meaning": "Confere a origem e integridade da captura, não a incidência da norma no caso.",
        }
        quality_gate["gates"]["legal_applicability"] = {
            "status": "not_machine_verified",
            "meaning": "A incidência jurídica continua sujeita a revisão profissional.",
        }
        quality_gate["gates"]["legal_verification"] = {
            "status": "review_required",
            "meaning": "A validação automática não certifica interpretação, vigência ou aplicabilidade jurídica.",
        }
        atomic_json(output / "quality_gate.json", quality_gate)
        gate_md = "# VALIDAÇÃO DA ENTREGA\n\n" + report["scope"] + "\n\n"
        gate_md += ("Entrega parcial: consultar questões e pendências identificadas na minuta.\n" if partial else
                    "Os controles técnicos passaram. A origem e a integridade das capturas oficiais foram conferidas separadamente da incidência jurídica, que não é certificada pelo validador. A avaliação de mérito foi produzida pela IA e exige revisão profissional.\n")
        atomic_text(output / "quality_gate.md", gate_md)
        # Keep analytical reasoning separate from the court-facing deliverable.
        reasoning = ["# FUNDAMENTAÇÃO ESTRATÉGICA", ""]
        for issue in review["issues"]:
            reasoning.extend(["## " + issue["question"], "", issue["subsumption"], "",
                              "Contraponto: " + issue["counterargument"], "", "Resposta: " + issue["response"], "",
                              "Prova: " + issue["evidence_assessment"], "", issue["conclusion"], ""])
        atomic_text(output / "fundamentacao_estrategica.md", "\n".join(reasoning))
    else:
        blocking_notes = errors + [f["description"] for f in findings if f.get("status") != "resolved" and f.get("delivery_effect") == "blocks_delivery"]
        atomic_json(output / "quality_gate.json", {"schema_version": "2.0", "task": safe_review.get("task", "analyze"), "can_describe_corpus": full_coverage,
                    "rules": ["Revisão pendente; não usar entregas anteriores como atuais."], "status": "review_required", "blocking_gates": ["legal_review"],
                    "can_issue_final_legal_conclusion": False, "errors": blocking_notes,
                    "execution_status": report["execution_status"], "technical_status": report["technical_status"],
                    "analysis_status": report["analysis_status"], "draft_status": report["draft_status"],
                    "professional_review_status": report["professional_review_status"],
                    "findings": findings, "issue_statuses": assessment["issue_statuses"],
                    "legal_status": "professional_review_required",
                    "gates": {
                        "legal_verification": {"status": "review_required"},
                        "official_source_integrity": {"status": source_integrity,
                                                       "meaning": "Confere apenas a origem/integridade da captura, não a incidência da norma."},
                        "legal_applicability": {"status": "not_machine_verified",
                                                 "meaning": "A incidência jurídica não é certificada pelo validador."},
                    }})
        atomic_text(output / "quality_gate.md", "# REVISÃO PENDENTE\n\n" + "\n".join("- " + e for e in blocking_notes))
        stale_deliverables = mark_previous_deliverables_stale(output, report["review_sha256"])
    manifest_path = output / "manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
        manifest["legal_review"] = report
        manifest["authorial_deliverable_status"] = "invalid_current_review" if errors else ("blocked_current_review" if blocked else ("partial_draft_for_professional_review" if partial else "draft_for_professional_review"))
        if stale_deliverables:
            manifest["superseded_deliverables"] = stale_deliverables
            manifest["superseded_deliverable"] = stale_deliverables[0]
        else:
            manifest.pop("superseded_deliverables", None)
            manifest.pop("superseded_deliverable", None)
        manifest["quality_gate"] = json.loads((output / "quality_gate.json").read_text(encoding="utf-8"))
        generated = ["legal_review_validation.json", "legal_review.json", "ficha_estrategica.json", "fundamentacao_estrategica.md", "quality_gate.json", "quality_gate.md", "minuta_peca.md", "analise_juridica.md", "indice_juridico.json", "indice_juridico.md", "research_registry.json", "analise_trabalhista.md", "calculo_trabalhista.json", "memoria_calculo_trabalhista.md", "desenvolvimento_trabalhista.md", "conciliacao_trabalhista.json", "conciliacao_trabalhista.md", "client_records.json", "relato_cliente.md", "relatorio_processual.md", "memoria_processual.md"]
        generated += ["contrato_provas_impactos.json", "contrato_provas_impactos.md"]
        manifest["generated_files"] = list(dict.fromkeys(manifest.get("generated_files", []) + [n for n in generated if (output / n).is_file()]))
        for stale in stale_deliverables:
            if (output / stale["path"]).is_file():
                manifest["generated_files"] = list(dict.fromkeys(manifest["generated_files"] + [stale["path"]]))
        try:
            from .helpers import sha256_file, write_process_bundle
        except ImportError:
            from helpers import sha256_file, write_process_bundle
        manifest["artifact_hashes"] = {name: sha256_file(output / name) for name in manifest["generated_files"] if name not in {"manifest.json", "processo_completo.zip"} and (output / name).is_file()}
        atomic_json(manifest_path, manifest)
        write_process_bundle(output)
    elif memory.get("client_records"):
        try:
            from .helpers import sha256_file, write_process_bundle
        except ImportError:
            from helpers import sha256_file, write_process_bundle
        artifacts = [p for p in output.iterdir() if p.is_file() and p.suffix != ".zip" and p.name != "intake_manifest.json"]
        atomic_json(output / "intake_manifest.json", {
            "schema_version": "1.0", "source_type": "client_accounts_without_document_uploads",
            "corpus_revision": memory["corpus_revision"], "received_records": len(memory["client_records"]),
            "document_pages": 0, "legal_review": report,
            "artifact_hashes": {p.name: sha256_file(p) for p in artifacts}})
        write_process_bundle(output)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Confere a síntese jurídica produzida pela IA e gera a entrega.")
    parser.add_argument("output", type=Path)
    parser.add_argument("--review", type=Path, required=True)
    args = parser.parse_args()
    result = finalize(args.output.resolve(), args.review.resolve())
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(result["status"] == "review_required")


if __name__ == "__main__":
    raise SystemExit(main())
