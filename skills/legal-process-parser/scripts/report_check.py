"""Conferência do relatório entregue contra o gate de cobertura probatória.

    python scripts/report_check.py RELATORIO.md [--case-dir CASO]

Vale também para relatório produzido em chat sem código: o texto entregue precisa
trazer, no corpo, a linha "Cobertura:" com contagens que fecham, estado coerente com
elas e nenhuma revisão seletiva por escolha apresentada como entrega parcial. Com
`--case-dir`, a linha é comparada com `matriz_cobertura_probatoria.json` do caso.

Confere a declaração, não o exame em si: uma linha correta não prova que as páginas
foram vistas. Saída 0 quando não há erro; 3 quando há.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

LINE_RE = re.compile(
    r"Cobertura:\s*(?P<total>\d+)\s+itens?\s*·\s*(?P<examinado>\d+)\s+examinados?\s*·\s*"
    r"(?P<limitacao>\d+)\s+com\s+limitação\s*·\s*(?P<impossibilidade>\d+)\s+pendentes?\s*\(impossibilidade\)\s*·\s*"
    r"(?P<nao_recebido>\d+)\s+não\s+recebidos?\s*·\s*(?P<omissao>\d+)\s+omiss(?:ão|ões)\s*·\s*"
    r"Estado:\s*\**\s*(?P<estado>AUDITORIA\s+(?:COMPLETA|PARCIAL|BLOQUEADA))", re.IGNORECASE)
# The template's own placeholder, inside an HTML comment, is not a declaration.
PLACEHOLDER_RE = re.compile(r"<!--.*?-->", re.DOTALL)
# Selective or sampled visual review chosen by the model (rule 5: omission, not PARCIAL).
SELECTIVE_RE = re.compile(
    r"(?:revis[ãa]o|inspe[çc][ãa]o|exame|an[áa]lise|leitura|cobertura|confer[êe]ncia)\s+visua(?:l|is)\s+"
    r"(?:\w+\s+){0,2}?(?:seletiv\w*|por\s+amostragem|amostra\w*|pontua(?:l|is)|parcia(?:l|is)|dirigid\w*)"
    r"|visual\s+seletiv\w*"
    r"|(?:seletiv\w*|amostragem|amostra)\s+(?:d[aeo]s?\s+)?(?:p[áa]ginas|imagens|documentos\s+visuais)"
    r"|cobertura\s+visual\s+(?:integral|total|completa)\b[^.\n]{0,80}?n[ãa]o\s+(?:foi\s+)?(?:certificad|realizad|feit)\w*",
    re.IGNORECASE)
CLAIM_RE = re.compile(r"\b(?:auditoria|cobertura|revis[ãa]o|an[áa]lise|leitura|exame)\s+(?:integral|completa|total)\b",
                      re.IGNORECASE)
STATE_KEY = {"AUDITORIA COMPLETA": "complete", "AUDITORIA PARCIAL": "partial", "AUDITORIA BLOQUEADA": "blocked"}


def _sentence(text: str, start: int, end: int) -> str:
    left = max(text.rfind(".", 0, start), text.rfind("\n", 0, start)) + 1
    right_candidates = [i for i in (text.find(".", end), text.find("\n", end)) if i != -1]
    return text[left:min(right_candidates) if right_candidates else len(text)].strip()


def parse_line(text: str) -> dict[str, Any] | None:
    lines = list(LINE_RE.finditer(PLACEHOLDER_RE.sub(" ", text)))
    if not lines:
        return None
    match = lines[-1]  # the final reconference block prevails over earlier drafts
    data: dict[str, Any] = {key: int(value) for key, value in match.groupdict().items() if key != "estado"}
    data["estado"] = re.sub(r"\s+", " ", match.group("estado").upper())
    data["occurrences"] = len(lines)
    return data


def check_report(text: str, matrix: dict[str, Any] | None = None) -> dict[str, Any]:
    """Errors block delivery; warnings ask for a human look."""
    errors: list[str] = []
    warnings: list[str] = []
    body = PLACEHOLDER_RE.sub(" ", text)
    line = parse_line(text)
    selective = [_sentence(body, m.start(), m.end()) for m in SELECTIVE_RE.finditer(body)]
    selective = list(dict.fromkeys(selective))
    if line is None:
        refers_annex = "matriz_cobertura" in body or "anexo" in body.lower()
        errors.append("Linha \"Cobertura:\" ausente do corpo do relatório"
                      + (" (remeter à matriz em anexo não basta)" if refers_annex else "")
                      + ": Cobertura: N itens · X examinados · Y com limitação · Z pendentes (impossibilidade) · "
                        "W não recebidos · 0 omissões · Estado: …")
    else:
        parts = line["examinado"] + line["limitacao"] + line["impossibilidade"] + line["nao_recebido"] + line["omissao"]
        if parts != line["total"]:
            errors.append(f"Contagens não fecham: {parts} por estado para {line['total']} itens")
        if line["omissao"]:
            errors.append(f"{line['omissao']} omissão(ões) declarada(s): omissão não é estado de entrega; "
                          "examinar ou registrar as tentativas antes de entregar")
        pending = line["impossibilidade"] + line["nao_recebido"]
        if line["estado"] == "AUDITORIA COMPLETA" and pending:
            errors.append("Estado COMPLETA com item pendente ou não recebido")
        if line["estado"] == "AUDITORIA PARCIAL" and not pending:
            errors.append("Estado PARCIAL sem item pendente por impossibilidade nem não recebido: "
                          "PARCIAL não acomoda exame deixado de fazer")
    if selective:
        quoted = "; ".join(f"\"{s[:140]}\"" for s in selective[:3])
        if line is None or not line["impossibilidade"]:
            errors.append("Revisão visual seletiva ou por amostragem declarada sem item pendente por impossibilidade: "
                          f"com visão disponível, é omissão, não entrega parcial ({quoted})")
        else:
            warnings.append("Revisão seletiva mencionada: confirmar que cada página não vista está na matriz como "
                            f"pendente por impossibilidade, com as tentativas registradas ({quoted})")
    if line and line["estado"] != "AUDITORIA COMPLETA":
        for match in CLAIM_RE.finditer(body):
            sentence = _sentence(body, match.start(), match.end())
            if not re.search(r"\bn[ãa]o\b|\bsem\b|\bexigid", sentence, re.IGNORECASE):
                warnings.append(f"\"{match.group(0)}\" em relatório {line['estado']}: \"integral\" ou \"completa\" "
                                f"só no estado COMPLETA (\"{sentence[:140]}\")")
    if matrix is not None:
        expected = matrix.get("reconference_line", "")
        if line is not None and LINE_RE.search(expected):
            reference = parse_line(expected) or {}
            differing = [key for key in ("total", "examinado", "limitacao", "impossibilidade", "nao_recebido", "omissao", "estado")
                         if reference.get(key) != line.get(key)]
            if differing:
                errors.append(f"Linha do relatório diverge da matriz do caso em {', '.join(differing)}: "
                              f"esperado \"{expected}\"")
        stale = matrix.get("corpus_revision")
        if stale and stale not in text and line is not None:
            warnings.append(f"Revisão do corpus ({stale[:12]}…) não citada no relatório; conferir se a matriz é a mesma da entrega")
    return {"status": "fail" if errors else "ok", "errors": errors, "warnings": list(dict.fromkeys(warnings)),
            "coverage_line": line,
            "scope": "Confere a declaração de cobertura do relatório; não atesta que o exame foi feito."}


def check_file(report: Path, case_dir: Path | None = None) -> dict[str, Any]:
    text = report.read_text(encoding="utf-8-sig")
    matrix = None
    if case_dir is not None:
        path = case_dir / "matriz_cobertura_probatoria.json"
        if not path.is_file():
            try:
                from .evidence_coverage import write_matrix
            except ImportError:
                from evidence_coverage import write_matrix  # type: ignore
            matrix = write_matrix(case_dir)
        else:
            matrix = json.loads(path.read_text(encoding="utf-8"))
    result = check_report(text, matrix)
    result["report"] = str(report)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Confere a declaração de cobertura de um relatório entregue")
    parser.add_argument("report", type=Path)
    parser.add_argument("--case-dir", type=Path, help="Caso com matriz_cobertura_probatoria.json para comparar")
    args = parser.parse_args(argv)
    try:
        result = check_file(args.report, args.case_dir)
    except (OSError, ValueError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "ok" else 3


if __name__ == "__main__":
    sys.exit(main())
