"""Deterministic candidate routing. The host must evaluate actual admissibility."""
from __future__ import annotations

import argparse
import json
import unicodedata
from pathlib import Path

CATALOG = Path(__file__).resolve().parents[1] / "references" / "procedural_catalog.json"


def canonical(value: str) -> str:
    text = "".join(c for c in unicodedata.normalize("NFD",value.casefold()) if unicodedata.category(c) != "Mn").strip().replace(" ","_")
    return {"civel":"civil","direito_de_familia":"familia","familia_e_sucessoes":"familia","sucessoes":"familia",
            "direito_do_trabalho":"trabalhista","direito_trabalhista":"trabalhista",
            "laboral":"trabalhista","labor":"trabalhista","labour":"trabalhista","criminal":"penal","processo_penal":"penal",
            "penal_militar":"militar","previdencia_privada":"previdencia_complementar","lgpd":"protecao_dados",
            "sus":"saude_publica","registral":"imobiliario","notarial":"imobiliario",
            "processo_civil":"processual_civil","seguros":"securitario","direito_securitario":"securitario",
            "recuperacao_judicial":"insolvencia","falencia":"insolvencia","falimentar":"insolvencia",
            "propriedade_intelectual":"propriedade_intelectual_digital","direito_digital":"propriedade_intelectual_digital",
            "regulatorio":"regulatorio_concorrencial","concorrencial":"regulatorio_concorrencial",
            "arbitragem":"arbitragem_mediacao","mediacao":"arbitragem_mediacao",
            "eca":"crianca_adolescente_educacional","infancia_e_juventude":"crianca_adolescente_educacional","educacional":"crianca_adolescente_educacional",
            "cartorio":"notarial_registral","registros_publicos":"notarial_registral",
            "aduaneiro":"aduaneiro_maritimo","maritimo":"aduaneiro_maritimo"}.get(text,text)


def _domain_matches(entry: dict, domain: str) -> bool:
    """'*' alcança todas as áreas, salvo as excluídas (ex.: contestação não é defesa penal)."""
    if domain in entry.get("excluded_domains", []):
        return False
    return domain in entry["domains"] or "*" in entry["domains"]


def candidates(domain: str, phase: str, family: str | None = None) -> dict:
    domain, phase = canonical(domain), canonical(phase)
    entries = json.loads(CATALOG.read_text(encoding="utf-8"))["entries"]
    selected = [entry for entry in entries if _domain_matches(entry, domain)
                and (phase in entry["phases"] or "*" in entry["phases"])
                and (not family or entry["family"] == family)]
    return {"domain":domain, "phase":phase, "candidates":selected,
            "status":"candidates_not_admissibility_confirmation",
            "limitation":"Sem candidato específico, pesquisar o instrumento próprio; não forçar classificação genérica."}


def validate_catalog_selection(review: dict) -> list[str]:
    if review.get("schema_version") != "4.0":
        return []
    assessment = review.get("piece_assessment", {})
    if assessment.get("status") != "selected":
        return []
    catalog = {item["id"]:item for item in json.loads(CATALOG.read_text(encoding="utf-8"))["entries"]}
    chosen = assessment.get("catalog_id")
    if chosen == "custom":
        return [] if assessment.get("custom_catalog_reason") and assessment.get("norm_ids") else ["Peça fora do catálogo exige razão específica e norma de cabimento vinculada"]
    if chosen not in catalog:
        return ["piece_assessment: catalog_id válido ou custom fundamentado obrigatório na v4"]
    entry = catalog[chosen]
    errors = []
    domain, phase = canonical(review.get("strategy",{}).get("domain","")), canonical(review.get("strategy",{}).get("phase",""))
    if not _domain_matches(entry, domain):
        errors.append("Peça do catálogo incompatível com a área confirmada; pesquisar instrumento próprio ou custom fundamentado")
    if "*" not in entry["phases"] and phase not in entry["phases"] and not (assessment.get("phase_exception_reason") and assessment.get("norm_ids")):
        errors.append("Fase da peça difere do catálogo; registrar phase_exception_reason e norma específica")
    if review.get("task") == "petition" and entry["family"] != review.get("piece_type"):
        errors.append("Peça específica do catálogo diverge da família da minuta")
    recorded = {check.get("check_id") for check in assessment.get("admissibility_checks", [])}
    if len(recorded) != len(assessment.get("admissibility_checks", [])):
        errors.append("Temas de admissibilidade duplicados")
    missing = set(entry["checks"]) - recorded
    if missing:
        errors.append("Peça selecionada sem conferir temas de admissibilidade: " + ", ".join(sorted(missing)))
    return errors


INDEX = CATALOG.with_name("procedural_catalog_index.md")
FAMILY_TITLES = {"inicial": "Iniciais e requerimentos", "contestacao": "Defesas", "replica": "Réplica",
                 "manifestacao": "Manifestações e incidentes", "recurso": "Recursos", "cumprimento": "Cumprimento e execução",
                 "pericia": "Perícia"}


def build_index() -> str:
    """Light index loaded by the router; the full entry is opened only for the chosen piece."""
    entries = json.loads(CATALOG.read_text(encoding="utf-8"))["entries"]
    lines = ["# Índice do catálogo de peças", "",
             f"{len(entries)} peças candidatas. Escolha pelo ramo e pela fase; abra só a entrada escolhida em "
             "`procedural_catalog.json` (checks, alternativas e fundamentos). Com código: "
             "`procedural_catalog.py --domain RAMO --phase FASE` ou MCP `list_procedural_pieces`. "
             "Candidato não confirma cabimento.", "",
             "Formato: id: fases; ramos (* = todos, salvo exclusões; N ramos = lista na entrada).", ""]
    families: dict[str, list[dict]] = {}
    for entry in entries:
        families.setdefault(entry["family"], []).append(entry)
    for family in sorted(families, key=lambda f: (list(FAMILY_TITLES).index(f) if f in FAMILY_TITLES else 99, f)):
        lines += [f"## {FAMILY_TITLES.get(family, family)}", ""]
        for entry in sorted(families[family], key=lambda e: e["id"]):
            domains = entry["domains"]
            shown = ", ".join(domains) if len(domains) <= 2 else f"{len(domains)} ramos"
            excluded = f" (exceto {', '.join(entry['excluded_domains'])})" if entry.get("excluded_domains") else ""
            lines.append(f"- {entry['id']}: {', '.join(entry['phases'])}; {shown}{excluded}")
        lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Localiza candidatos por área/fase; não decide cabimento jurídico")
    parser.add_argument("--domain")
    parser.add_argument("--phase")
    parser.add_argument("--family")
    parser.add_argument("--write-index", action="store_true", help="Regenera references/procedural_catalog_index.md")
    args = parser.parse_args()
    if args.write_index:
        INDEX.write_text(build_index(), encoding="utf-8")
        print(json.dumps({"index": INDEX.name, "characters": len(INDEX.read_text(encoding="utf-8"))}, ensure_ascii=False))
        return 0
    if not (args.domain and args.phase):
        parser.error("--domain e --phase são obrigatórios (ou --write-index)")
    print(json.dumps(candidates(args.domain, args.phase, args.family), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
