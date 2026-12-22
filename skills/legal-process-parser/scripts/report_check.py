"""Conferência da entrega contra o gate de cobertura probatória.

    python scripts/report_check.py RELATORIO.md [--case-dir CASO]
    python scripts/report_check.py PACOTE.zip|PASTA            # relatório, matriz, progresso e pré-petição juntos
    python scripts/report_check.py FICHA.md --pre-peticao

Vale também para entrega produzida em chat sem código; roda só com a biblioteca padrão,
inclusive no Python da própria sessão, sem rede. Confere:

- a linha "Cobertura:" no corpo, com contagens que fecham e estado coerente;
- a matriz em tabela, só com os cinco estados do gate, e a igualdade entre ela e a linha;
- exame seletivo, não feito ou por amostragem admitido em qualquer camada (visual, texto, áudio);
- cada linha da matriz: camadas exigidas e concluídas, faixas de páginas, tentativas, item repetido;
- andamento (ANDAMENTO) apresentado como auditoria;
- o progresso por faixas (progresso_visual.md) contra o estado declarado;
- a ficha de pré-petição, quando houver.

Confere a declaração, não o exame em si: uma linha correta não prova que as páginas
foram vistas nem que os áudios foram ouvidos. A leitura do texto livre pega só parte das
frases que admitem omissão (medida em evaluation/coverage_phrases.json): aprovação não é
prova de exame completo. Saída 0 sem erro; 3 com erro; 2 se a
entrada não puder ser lida.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
import zipfile
from pathlib import Path
from typing import Any

try:
    from .coverage_language import admissions
except ImportError:
    from coverage_language import admissions  # type: ignore

STATES = ("examinado", "examinado_com_limitacao", "pendente_impossibilidade", "nao_recebido", "pendente_omissao")
LINE_KEYS = {"examinado": "examinado", "examinado_com_limitacao": "limitacao",
             "pendente_impossibilidade": "impossibilidade", "nao_recebido": "nao_recebido", "pendente_omissao": "omissao"}
PROGRESS_STATES = ("ANDAMENTO", "INCOMPLETA POR OMISSAO")
STATE_HEADERS = {"estado", "status", "situacao", "cobertura"}


def fold(text: str) -> str:
    """Lowercase without accents: chat deliveries often drop them ("nao transcritos")."""
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)).lower()


_SEP = r"\s*[·•|;,–—-]?\s*"
LINE_RE = re.compile(
    r"cobertura:\s*(?P<total>\d+)\s+ite(?:m|ns)" + _SEP + r"(?P<examinado>\d+)\s+examinados?" + _SEP +
    r"(?P<limitacao>\d+)\s+com\s+limitac(?:ao|oes)" + _SEP + r"(?P<impossibilidade>\d+)\s+pendentes?\s*\(?(?:por\s+)?impossibilidade\)?" + _SEP +
    r"(?P<nao_recebido>\d+)\s+nao\s+recebidos?" + _SEP + r"(?P<omissao>\d+)\s+omiss(?:ao|oes)" + _SEP +
    r"estado:\s*(?P<estado>(?:auditoria\s+)?(?:completa|parcial|bloqueada)|andamento|incompleta\s+por\s+omissao)"
    r"(?P<ressalva>\s+com\s+ressalvas?)?(?:\s*\(\s*(?P<vistos>\d+)\s+de\s+(?P<de>\d+)[^)]*\))?")
THOUSANDS_RE = re.compile(r"(?<![\d.,/-])(\d{1,3})((?:\.\d{3})+)(?![\d,/-]|\.\d)")
PLACEHOLDER_RE = re.compile(r"<!--.*?-->", re.DOTALL)
GENERIC_MEDIA_RE = re.compile(r"(?:atos|links?\s+de\s+atos)\s+(?:com\s+referencia\s+)?audiovisua(?:l|is)[^.\n]{0,40}?"
                              r"nao\s+(?:foram\s+)?reproduzid\w*|midias?\s+nao\s+reproduzid\w*")
CLAIM_RE = re.compile(r"\b(?:auditoria|cobertura|revisao|analise|leitura|exame)\s+(?:integral|completa|total)\b")
AUDIT_LABEL_RE = re.compile(r"\bauditoria\s+(?:focal\s+)?(?:parcial|completa|integral|processual\s+parcial)\b"
                            r"|estado:\s*\**\s*(?:auditoria|parcial)\b")
RANGE_RE = re.compile(r"(\d+)\s*(?:[-–—]|a|ate)\s*(\d+)|(\d+)")


def numbers(text: str) -> str:
    """"2.081" is two thousand and eighty-one, not 2."""
    return THOUSANDS_RE.sub(lambda m: m.group(1) + m.group(2).replace(".", ""), text)


def _sentence(text: str, start: int, end: int) -> str:
    left = max(text.rfind(".", 0, start), text.rfind("\n", 0, start)) + 1
    right_candidates = [i for i in (text.find(".", end), text.find("\n", end)) if i != -1]
    return text[left:min(right_candidates) if right_candidates else len(text)].strip(" |*#-")


def _quotes(text: str, regex: re.Pattern[str], limit: int = 3) -> list[str]:
    found = [_sentence(text, m.start(), m.end()) for m in regex.finditer(text)]
    return [s[:140] for s in dict.fromkeys(found)][:limit]


def parse_line(text: str) -> dict[str, Any] | None:
    plain = re.sub(r"[*`]|(?<!\w)_|_(?!\w)|^\s*>+", " ", fold(PLACEHOLDER_RE.sub(" ", text)), flags=re.MULTILINE)
    lines = list(LINE_RE.finditer(numbers(plain)))
    if not lines:
        return None
    match = lines[-1]  # the final reconference block prevails over earlier drafts
    data: dict[str, Any] = {key: int(match.group(key)) for key in
                            ("total", "examinado", "limitacao", "impossibilidade", "nao_recebido", "omissao")}
    data["estado"] = re.sub(r"\s+", " ", match.group("estado").upper())
    if data["estado"] in {"COMPLETA", "PARCIAL", "BLOQUEADA"}:
        data["estado"] = "AUDITORIA " + data["estado"]
    if match.group("ressalva"):
        data["ressalva"] = True
    if match.group("vistos"):
        data["vistos"], data["de"] = int(match.group("vistos")), int(match.group("de"))
    data["occurrences"] = len(lines)
    return data


# ---------------------------------------------------------------- matrix tables

def _cells(row: str) -> list[str]:
    row = row.strip()
    row = row[1:] if row.startswith("|") else row
    row = row[:-1] if row.endswith("|") and not row.endswith("\\|") else row
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", row)]


def _tables(text: str) -> list[tuple[list[str], list[list[str]]]]:
    tables, lines, index = [], text.splitlines(), 0
    while index < len(lines) - 1:
        if lines[index].lstrip().startswith("|") and re.match(r"^\s*\|?\s*:?-{3,}", lines[index + 1]):
            header, rows = _cells(lines[index]), []
            index += 2
            while index < len(lines) and lines[index].lstrip().startswith("|"):
                rows.append(_cells(lines[index]))
                index += 1
            tables.append((header, rows))
        else:
            index += 1
    return tables


def classify_state(value: str) -> str | None:
    text = fold(value)
    text = text.split("·")[0].strip(" *`")
    if text.replace(" ", "_") in STATES:
        return text.replace(" ", "_")
    if text.startswith("examinado com limitacao"):
        return "examinado_com_limitacao"
    if text == "examinado":
        return "examinado"
    if text.startswith("pendente") and "omissao" in text:
        return "pendente_omissao"
    if text.startswith("pendente") and "impossibilidade" in text:
        return "pendente_impossibilidade"
    if text.startswith("nao recebido"):
        return "nao_recebido"
    return None


ITEM_HEADERS = ("item", "arquivo", "documento", "midia", "prova", "fonte", "peca", "bloco", "evidencia", "id")
NO_ATTEMPT_RE = re.compile(r"^(?:n\s*/?\s*a|nao\s+(?:tent\w+|houve|se\s+aplica|aplicavel|ha|fiz|registrad\w+)|nenhum\w*|sem\s+tentativas?|pendente|a\s+tentar)\b[^;]{0,20}$|^[-—–.?\s]*$")
UNDONE_RE = re.compile(r"\bnao\s+(?:feit|vist|lid|ouvid|examinad|realizad|conferid\w*\s+visual|transcrit|inspecionad|abert)\w*|\bpendentes?\b|\bfalt(?:a|am|ou|ando)\b|"
                       r"\bsem\s+(?:exame|leitura|inspecao|escuta|transcricao|visual)\b|\bpor\s+(?:ler|ver|ouvir|examinar)\b")
ALL_RE = re.compile(r"\b(?:tod[oa]s|integra(?:l|is)|complet[oa]s?|pela\s+versao)\b")


def is_coverage_table(header: list[str]) -> bool:
    """One row per item with its state; a count by state ("Estado | Quantidade") or a table of theses is not."""
    folded = [fold(c).strip(" *`") for c in header]
    return any(c in STATE_HEADERS for c in folded) and any(re.match(rf"(?:{'|'.join(ITEM_HEADERS)})s?\b", c) for c in folded)


def _row_problems(cells: dict[str, str], state: str) -> list[str]:
    problems = []
    done, required = fold(cells.get("concluidas", "")), fold(cells.get("exigidas", ""))
    if state == "pendente_impossibilidade" and NO_ATTEMPT_RE.match(fold(cells.get("tentativas", "")).strip()):
        problems.append("impossibilidade sem tentativa registrada: sem tentativas, é omissão")
    if state not in {"examinado", "examinado_com_limitacao"}:
        return problems
    pending = fold(cells.get("pendencias", ""))
    if UNDONE_RE.search(re.sub(r"\b(?:nada|nenhum\w*|sem)\s+penden\w+", " ", pending)):
        problems.append(f"examinado com exame por fazer (\"{pending[:60]}\")")
    if "concluidas" in cells and "exigidas" in cells and not ALL_RE.search(done):
        missing = [layer for layer in re.split(r"[,;+/]|\be\b", required) if len(layer.strip()) > 2 and layer.split()[0][:6] not in done]
        if missing:
            problems.append("camada exigida e não concluída: " + ", ".join(layer.strip() for layer in missing))
    units = re.search(r"(\d+)\s*(?:pag|pp|fl|folha)", numbers(fold(cells.get("unidades", ""))))
    if units:
        for part in done.split(";"):
            name = part.strip().split(" ")[0]
            seen = _pages(part) if re.match(r"(?:visual|texto|leitura)", name) else set()
            absent = sorted(set(range(1, int(units.group(1)) + 1)) - seen) if seen else []
            if absent:
                problems.append(f"{name}: faltam as páginas {_ranges(absent)}")
    return problems


def check_matrix(text: str) -> dict[str, Any]:
    """Every coverage row must use one of the five gate states and be coherent with its own columns."""
    errors: list[str] = []
    counts = {state: 0 for state in STATES}
    unknown: dict[str, int] = {}
    seen: dict[str, int] = {}
    problems: dict[str, list[str]] = {}
    tables = [(h, r) for h, r in _tables(PLACEHOLDER_RE.sub(" ", text)) if is_coverage_table(h)]
    if not tables:
        return {"errors": ["Matriz sem tabela com colunas de item e \"Estado\" (um item por linha, estados do gate)"],
                "counts": None, "items": 0}
    for header, rows in tables:
        folded = [fold(c).strip(" *`") for c in header]
        column = next(i for i, c in enumerate(folded) if c in STATE_HEADERS)
        item_column = next(i for i, c in enumerate(folded) if re.match(rf"(?:{'|'.join(ITEM_HEADERS)})s?\b", c))
        named = {key: i for i, c in enumerate(folded) for key, start in (("exigidas", "camadas exig"), ("concluidas", "camadas conc"),
                 ("tentativas", "tentativa"), ("pendencias", "pendencia"), ("unidades", "unidade")) if c.startswith(start)}
        for row in rows:
            if len(row) <= column or not any(row):
                continue
            item = fold(row[item_column]).strip(" *`") if len(row) > item_column else ""
            if re.match(r"(?:sub)?tota(?:l|is)\b|soma\b", item):
                continue
            state = classify_state(row[column])
            if state is None:
                unknown[row[column][:60]] = unknown.get(row[column][:60], 0) + 1
                continue
            counts[state] += 1
            if item not in {"", "—", "-"}:
                seen[item] = seen.get(item, 0) + 1
            cells = {key: row[i] for key, i in named.items() if len(row) > i}
            cells.setdefault("tentativas", "")
            for problem in _row_problems(cells, state):
                problems.setdefault(problem, []).append(row[item_column][:50])
    if unknown:
        listed = "; ".join(f"\"{k}\" ({v})" for k, v in sorted(unknown.items(), key=lambda kv: -kv[1])[:5])
        errors.append(f"Estados fora do gate em {sum(unknown.values())} linha(s): {listed}. Use examinado, "
                      "examinado_com_limitacao, pendente_impossibilidade, nao_recebido ou pendente_omissao")
    for problem, items in problems.items():
        errors.append(f"{len(items)} linha(s) com {problem} — {', '.join(items[:3])}")
    repeated = [f"{name} ({count}x)" for name, count in seen.items() if count > 1]
    if repeated:
        errors.append("Item repetido na matriz: " + ", ".join(repeated[:5]))
    return {"errors": errors, "counts": counts, "items": sum(counts.values()) + sum(unknown.values())}


# ---------------------------------------------------------------- progress by ranges

def _pages(spec: str) -> set[int]:
    pages: set[int] = set()
    for match in RANGE_RE.finditer(numbers(fold(spec))):
        if match.group(3):
            pages.add(int(match.group(3)))
        else:
            low, high = sorted((int(match.group(1)), int(match.group(2))))
            pages.update(range(low, high + 1))
    return pages


def _ranges(numbers: list[int]) -> str:
    if not numbers:
        return "—"
    parts, start, previous = [], numbers[0], numbers[0]
    for number in numbers[1:] + [None]:
        if number is not None and number == previous + 1:
            previous = number
            continue
        parts.append(f"{start}–{previous}" if previous != start else str(start))
        if number is not None:
            start = previous = number
    return ", ".join(parts)


def check_progress(text: str) -> dict[str, Any]:
    """progresso_visual.md: | Documento | Total | Vistas | … — computes what is still missing."""
    documents, errors = [], []
    for header, rows in _tables(text):
        folded = [fold(c) for c in header]
        try:
            total_col = next(i for i, c in enumerate(folded) if c.startswith("total") or c in {"paginas", "unidades"})
            seen_col = next(i for i, c in enumerate(folded) if c.startswith("vist") or c.startswith("examinad") or c.startswith("ouvid"))
        except StopIteration:
            continue
        for row in rows:
            if len(row) <= max(total_col, seen_col) or not row[0]:
                continue
            digits = re.findall(r"\d+", numbers(row[total_col]))
            if not digits or re.match(r"(?:sub)?total\b", fold(row[0]).strip(" *`")):
                continue
            total = int(digits[0])
            seen = {p for p in _pages(row[seen_col]) if 1 <= p <= total}
            if not seen and ALL_RE.search(fold(row[seen_col])) and not re.search(r"\bnao\b|\bsem\b|\bexceto\b|\bmenos\b", fold(row[seen_col])):
                seen = set(range(1, total + 1))
            outside = {p for p in _pages(row[seen_col]) if p > total}
            if outside:
                errors.append(f"{row[0]}: faixa vista além do total ({total})")
            missing = sorted(set(range(1, total + 1)) - seen)
            documents.append({"documento": row[0], "total": total, "vistas": len(seen), "faltam": _ranges(missing)})
    return {"errors": errors, "documents": documents, "seen": sum(d["vistas"] for d in documents),
            "total": sum(d["total"] for d in documents)}


# ---------------------------------------------------------------- pre-petition sheet

PRE_PETITION_SECTIONS = {
    "via": "Via escolhida", "pedidos": "Pedidos e períodos", "processos": "Pedido × processos anteriores",
    "prescri": "Prescrição", "diverg": "Divergências entre fontes", "provas": "Provas faltantes", "cobertura": "Cobertura",
}
# Guidance of templates/pre_peticao.md: left in place, the section was not filled (kept equal by a test).
TEMPLATE_GUIDANCE = (
    "Ação (rito, juízo, competência) ou incidente no processo existente, com o motivo.",
    "Cada pedido com período, base de cálculo e fonte da prova.",
    "Marco inicial (fim do aviso prévio projetado, OJ 83 SDI-1), bienal, quinquenal e interrupções.",
    "Datas, valores e fatos que diferem entre documentos, com a fonte prevalente e o porquê.",
    "Cada prova a pedir, para que fato e a quem.",
    "0000000-00.2024.5.00.0000",
)
UNFILLED_RE = re.compile(r"\{\{[^}]*\}\}|\ba\s+definir\b|\btodo\b|\bxxx\b|\[preencher[^\]]*\]")


def check_pre_petition(text: str) -> dict[str, Any]:
    """The sheet that must be complete before a petition is drafted (P2): sections, no placeholders, request × prior cases."""
    errors: list[str] = []
    body = fold(PLACEHOLDER_RE.sub(" ", text))
    headings = [h for h in re.findall(r"^#{1,4}\s*(.+)$", body, re.MULTILINE)]
    for key, name in PRE_PETITION_SECTIONS.items():
        if not any(key in h for h in headings):
            errors.append(f"Ficha de pré-petição sem a seção \"{name}\"")
    flat = re.sub(r"\s+", " ", body)
    guidance = [g for g in TEMPLATE_GUIDANCE if fold(g) in flat]
    if guidance:
        errors.append("Texto do modelo no lugar do conteúdo: " + "; ".join(f"\"{g[:60]}\"" for g in guidance))
    for heading, content in re.findall(r"^#{2,4}\s*(.+)\n((?:(?!#{1,4}\s).*\n?)*)", body, re.MULTILINE):
        if any(key in heading for key in PRE_PETITION_SECTIONS) and not content.strip():
            errors.append(f"Seção vazia: \"{heading.strip()}\"")
    unfilled = sorted(set(m.group(0) for m in UNFILLED_RE.finditer(body)))
    if unfilled:
        errors.append(f"Campos não preenchidos: {', '.join(unfilled[:5])}")
    table = next(((h, r) for h, r in _tables(text) if any("process" in fold(c) and "anterior" in fold(c) for c in h)), None)
    if table is None:
        errors.append("Sem tabela pedido × processos anteriores (coluna \"Processos anteriores\")")
    else:
        header, rows = table
        if not rows:
            errors.append("Tabela pedido × processos anteriores vazia")
        for row in rows:
            blanks = [header[i] for i, cell in enumerate(row[:len(header)]) if fold(cell) in {"", "—", "-"}]
            if blanks:
                errors.append(f"Pedido \"{row[0][:50]}\": coluna(s) vazia(s) {', '.join(blanks)}")
    line = parse_line(text)
    if line is None:
        errors.append("Ficha sem a linha \"Cobertura:\" da matriz em que se apoia")
    elif line["estado"] not in {"AUDITORIA COMPLETA", "AUDITORIA PARCIAL"}:
        errors.append(f"Peça só sobre auditoria COMPLETA ou PARCIAL; estado declarado: {line['estado']}")
    return {"errors": errors}


# ---------------------------------------------------------------- report

def check_report(text: str, matrix: dict[str, Any] | None = None, *, matrix_counts: dict[str, int] | None = None,
                 progress: dict[str, Any] | None = None) -> dict[str, Any]:
    """Errors block delivery; warnings ask for a human look."""
    errors: list[str] = []
    warnings: list[str] = []
    body = fold(PLACEHOLDER_RE.sub(" ", text))
    line = parse_line(text)
    in_progress = bool(line and line["estado"] in PROGRESS_STATES)
    admitted = admissions(re.sub(r"\bcobertura:\W*\d[^\n]*", "", body))
    selective, media_gaps, gaps = ([a["sentence"] for a in admitted if a["kind"] == kind and a["certainty"] == "certain"][:3]
                                   for kind in ("partial", "media", "gap"))
    doubtful = [a["sentence"] for a in admitted if a["certainty"] == "doubtful"][:3]
    if line is None:
        refers_annex = "matriz_cobertura" in body or "anexo" in body
        errors.append("Linha \"Cobertura:\" ausente do corpo do relatório"
                      + (" (remeter à matriz em anexo não basta)" if refers_annex else "")
                      + ": Cobertura: N itens · X examinados · Y com limitação · Z pendentes (impossibilidade) · "
                        "W não recebidos · 0 omissões · Estado: …")
    else:
        parts = line["examinado"] + line["limitacao"] + line["impossibilidade"] + line["nao_recebido"] + line["omissao"]
        if line.get("ressalva"):
            errors.append("Estado \"com ressalvas\" não existe: usar COMPLETA, PARCIAL, BLOQUEADA ou ANDAMENTO e pôr a ressalva na linha do item")
        if parts != line["total"]:
            errors.append(f"Contagens não fecham: {parts} por estado para {line['total']} itens")
        pending = line["impossibilidade"] + line["nao_recebido"]
        if line["omissao"] and not in_progress:
            errors.append(f"{line['omissao']} omissão(ões) declarada(s): omissão não é estado de entrega; examinar, "
                          "registrar as tentativas ou entregar como ANDAMENTO (sem chamar de auditoria)")
        if line["estado"] == "AUDITORIA COMPLETA" and pending:
            errors.append("Estado COMPLETA com item pendente ou não recebido")
        if line["estado"] == "AUDITORIA PARCIAL" and not pending:
            errors.append("Estado PARCIAL sem item pendente por impossibilidade nem não recebido: "
                          "PARCIAL não acomoda exame deixado de fazer")
        if in_progress:
            if not line["omissao"]:
                warnings.append("ANDAMENTO sem omissão: se tudo foi examinado, declarar o estado de auditoria")
            warnings.append("Entrega em ANDAMENTO: não é auditoria e não serve de base para peça; continuar o exame")
            labels = _quotes(body, AUDIT_LABEL_RE)
            if labels:
                errors.append(f"Andamento rotulado como auditoria: {'; '.join(repr(s) for s in labels)}")
    if selective:
        quoted = "; ".join(f"\"{s}\"" for s in selective)
        if in_progress:
            warnings.append(f"Exame seletivo declarado no andamento: as faixas restantes seguem pendentes ({quoted})")
        elif line is None or not line["impossibilidade"]:
            errors.append("Exame seletivo, focal ou por amostragem declarado sem item pendente por impossibilidade: "
                          f"com a capacidade disponível, é omissão, não entrega parcial ({quoted})")
        else:
            warnings.append("Exame seletivo mencionado: confirmar que cada unidade não examinada está na matriz como "
                            f"pendente por impossibilidade, com as tentativas registradas ({quoted})")
    if media_gaps and not in_progress and (line is None or not line["impossibilidade"]):
        errors.append("Mídia sem transcrição ou sem escuta declarada sem pendência por impossibilidade (tentativas da "
                      f"escada) nem andamento: {'; '.join(repr(s) for s in media_gaps)}")
    if gaps and not in_progress and (line is None or not line["impossibilidade"]):
        errors.append("Exame não feito admitido no texto, sem pendência por impossibilidade nem andamento: "
                      + "; ".join(repr(s) for s in gaps))
    if doubtful:
        warnings.append("Frase entre aspas que pode admitir exame não feito; conferir quem fala: " + "; ".join(repr(s) for s in doubtful))
    generic = _quotes(body, GENERIC_MEDIA_RE)
    if generic:
        warnings.append("Mídias citadas descritas em bloco: listar uma linha por mídia citada e não recebida, "
                        f"com o fato que ela pode afetar ({'; '.join(repr(s) for s in generic)})")
    if line and line["estado"] != "AUDITORIA COMPLETA":
        for match in CLAIM_RE.finditer(body):
            sentence = _sentence(body, match.start(), match.end())
            if not re.search(r"\bnao\b|\bsem\b|\bexigid", sentence):
                warnings.append(f"\"{match.group(0)}\" em entrega {line['estado']}: \"integral\" ou \"completa\" "
                                f"só no estado COMPLETA (\"{sentence[:140]}\")")
    if matrix_counts is not None and line is not None:
        declared = {state: line[key] for state, key in LINE_KEYS.items()}
        differing = [state for state in STATES if declared[state] != matrix_counts[state]]
        if differing or line["total"] != sum(matrix_counts.values()):
            errors.append("Linha \"Cobertura:\" diverge da tabela da matriz: "
                          + ", ".join(f"{s} {declared[s]}≠{matrix_counts[s]}" for s in differing or STATES))
    if progress and progress["total"] and line is not None:
        missing = progress["total"] - progress["seen"]
        if line["estado"] == "AUDITORIA COMPLETA" and missing:
            errors.append(f"Estado COMPLETA com {missing} unidade(s) ainda não vista(s) no progresso por faixas")
        if in_progress and line.get("de") and (line["vistos"], line["de"]) != (progress["seen"], progress["total"]):
            errors.append(f"ANDAMENTO declara {line['vistos']} de {line['de']}, o progresso registra "
                          f"{progress['seen']} de {progress['total']}")
    if matrix is not None:
        expected = matrix.get("reconference_line", "")
        reference = parse_line(expected) if expected else None
        if line is not None and reference:
            differing = [key for key in ("total", "examinado", "limitacao", "impossibilidade", "nao_recebido", "omissao", "estado")
                         if reference.get(key) != line.get(key)]
            if differing:
                errors.append(f"Linha do relatório diverge da matriz do caso em {', '.join(differing)}: esperado \"{expected}\"")
        stale = matrix.get("corpus_revision")
        if stale and stale not in text and line is not None:
            warnings.append(f"Revisão do corpus ({stale[:12]}…) não citada no relatório; conferir se a matriz é a mesma da entrega")
    return {"status": "fail" if errors else "ok", "errors": errors, "warnings": list(dict.fromkeys(warnings)),
            "coverage_line": line,
            "scope": "Confere a declaração de cobertura da entrega; não atesta que o exame foi feito."}


# ---------------------------------------------------------------- files and packages

def _case_matrix(case_dir: Path) -> dict[str, Any]:
    path = case_dir / "matriz_cobertura_probatoria.json"
    if path.is_file() and not (case_dir / "case_memory.json").is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    # With the case at hand the matrix is rebuilt: a stored one may predate later readings or files.
    try:
        from .evidence_coverage import write_matrix
    except ImportError:
        from evidence_coverage import write_matrix  # type: ignore
    return write_matrix(case_dir)


def check_file(report: Path, case_dir: Path | None = None) -> dict[str, Any]:
    if report.is_dir() or zipfile.is_zipfile(report):
        return check_package(report, case_dir)
    text = report.read_text(encoding="utf-8-sig")
    result = check_report(text, _case_matrix(case_dir) if case_dir is not None else None)
    result["report"] = str(report)
    return result


def _package_texts(package: Path) -> dict[str, str]:
    texts: dict[str, str] = {}
    if package.is_dir():
        for path in sorted(package.rglob("*")):
            if path.is_file() and path.suffix.lower() in {".md", ".txt"} and path.stat().st_size < 20 * 1024 ** 2:
                texts[path.relative_to(package).as_posix()] = path.read_text(encoding="utf-8-sig", errors="replace")
        return texts
    with zipfile.ZipFile(package) as archive:
        for info in archive.infolist():
            name = info.filename
            if (not info.is_dir() and Path(name).suffix.lower() in {".md", ".txt"} and info.file_size < 20 * 1024 ** 2
                    and ".." not in Path(name).parts):
                texts[name] = archive.read(info).decode("utf-8-sig", errors="replace")
    return texts


def _role(name: str, text: str = "") -> str | None:
    base = fold(Path(name).stem)
    if "matriz" in base and "cobertura" not in base and not any(is_coverage_table(h) for h, _ in _tables(text)):
        return None  # matriz_teses.md, matriz_de_provas.md: other tables of the delivery
    for role, keys in (("matrix", ("matriz",)), ("progress", ("progresso",)), ("pre_petition", ("pre_peticao", "prontidao")),
                       ("report", ("relatorio",))):
        if any(key in base for key in keys):
            return role
    return None


def check_package(package: Path, case_dir: Path | None = None) -> dict[str, Any]:
    """Report, matrix, progress and pre-petition sheet checked together, as delivered."""
    texts = _package_texts(package)
    roles: dict[str, list[str]] = {}
    for name in texts:
        role = _role(name, texts[name])
        if role:
            roles.setdefault(role, []).append(name)
    errors: list[str] = []
    files: dict[str, Any] = {}
    matrix_result = None
    if roles.get("matrix"):
        matrix_result = check_matrix("\n".join(texts[n] for n in roles["matrix"]))
        files["matriz"] = {"files": roles["matrix"], "errors": matrix_result["errors"], "counts": matrix_result["counts"]}
        errors.extend(f"matriz: {e}" for e in matrix_result["errors"])
    else:
        errors.append("Pacote sem matriz de cobertura (arquivo matriz_cobertura_probatoria.md)")
    progress = None
    if roles.get("progress"):
        progress = check_progress("\n".join(texts[n] for n in roles["progress"]))
        files["progresso"] = {"files": roles["progress"], **progress}
        errors.extend(f"progresso: {e}" for e in progress["errors"])
    report_names = roles.get("report", [])
    if not report_names:
        errors.append("Pacote sem relatório (arquivo relatorio*.md)")
    for name in report_names:
        counts = matrix_result["counts"] if matrix_result and not matrix_result["errors"] else None
        result = check_report(texts[name], _case_matrix(case_dir) if case_dir else None,
                              matrix_counts=counts, progress=progress)
        files[name] = result
        errors.extend(f"{name}: {e}" for e in result["errors"])
    for name in roles.get("pre_petition", []):
        result = check_pre_petition(texts[name])
        files[name] = result
        errors.extend(f"{name}: {e}" for e in result["errors"])
    warnings = [f"{n}: {w}" for n, r in files.items() if isinstance(r, dict) for w in r.get("warnings", [])]
    return {"status": "fail" if errors else "ok", "package": str(package), "errors": errors, "warnings": warnings,
            "files": files, "scope": "Confere a declaração de cobertura da entrega; não atesta que o exame foi feito."}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Confere a declaração de cobertura de um relatório ou pacote entregue")
    parser.add_argument("report", type=Path, help="Relatório (.md/.txt), pasta ou ZIP da entrega")
    parser.add_argument("--case-dir", type=Path, help="Caso com matriz_cobertura_probatoria.json para comparar")
    parser.add_argument("--pre-peticao", action="store_true", help="Conferir o arquivo como ficha de pré-petição")
    args = parser.parse_args(argv)
    try:
        if args.pre_peticao:
            result = check_pre_petition(args.report.read_text(encoding="utf-8-sig"))
            result["status"] = "fail" if result["errors"] else "ok"
        else:
            result = check_file(args.report, args.case_dir)
    except (OSError, ValueError, zipfile.BadZipFile) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "ok" else 3


if __name__ == "__main__":
    sys.exit(main())
