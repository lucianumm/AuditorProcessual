"""Reconfere no texto oficial as autoridades legislativas pendentes, vencidas e a vencer dos dois catálogos.

Uso de manutenção (não é carregado pela skill em atendimento):

    python scripts/catalog_recheck.py --cache .intake-cache --report conferencia.json [--apply] [--limit N]

Para cada autoridade `pendente_conferencia_oficial` de lei, código, decreto ou da
Constituição, a norma é resolvida nos dados abertos do Senado, o texto compilado é
capturado no normas.leg.br com recibo (mesma via de `catalog_intake.py`), o artigo é
localizado fora de redação riscada e o assunto curado precisa encontrar apoio no
próprio artigo (palavras significativas do assunto presentes no texto do artigo).
Só então a entrada passa a `localizado_no_texto_oficial` (ou `revogado`/`sem_vigencia`
quando o portal assim indicar). O que falha continua pendente e vai para o relatório
com o motivo.

Conferência vencida é renovada quando o texto é o mesmo já lido ou quando nenhuma marca de alteração é
posterior à última leitura. Se há marca nova, a entrada não é renovada: vai para `changed`, para alguém ler
o que mudou e rever o que o catálogo diz. Ordem da rodada: vencidas, a vencer, nunca conferidas; `--limit`
distribui os vencimentos seguintes. A localização não certifica vigência na data dos fatos nem incidência.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from catalog_intake import article_text, fold, load_act, ORIGINAL_NOTE, RECENT_MARKER_YEAR  # noqa: E402

sys.path.insert(0, str(ROOT / "skills" / "legal-process-parser"))
from scripts.catalog_status import CATALOGS, freshness  # noqa: E402
from scripts.legislation_lookup import article_report  # noqa: E402

CATALOG = CATALOGS["domain"]
LEGISLATION = {"statute", "constitution", "regulation", "constitutional_amendment"}
MARK_DATE = re.compile(r"de (\d{1,2})[º°]?/(\d{1,2})/(\d{4})")
NAMED = {"codigo civil": "LEI:10406:2002", "codigo de processo civil": "LEI:13105:2015", "codigo tributario nacional": "LEI:5172:1966",
         "codigo de defesa do consumidor": "LEI:8078:1990", "constituicao federal": "CF", "codigo penal": "DL:2848:1940",
         "codigo de processo penal": "DL:3689:1941", "consolidacao das leis do trabalho": "DL:5452:1943"}
ACT = re.compile(r"(lei complementar|decreto-lei|decreto|medida provisoria|lei)\s+(?:n[.ºo°]*\s*)?([\d.]+(?:-\d+)?)\s*/\s*(\d{4})")
KIND = {"lei complementar": "LC", "decreto-lei": "DL", "decreto": "DEC", "medida provisoria": "MPV", "lei": "LEI"}
STOP = set("a ao aos as com como da das de do dos e em entre na nas no nos o os ou para pela pelas pelo pelos por "
           "que se sem sob sobre um uma regras regra hipoteses hipotese casos caso efeitos efeito".split())


def act_for(law: str) -> str | None:
    folded = re.sub(r"\blc\s+(?=\d)", "lei complementar ", fold(law))
    if folded.startswith("adct") or "disposicoes constitucionais transitorias" in folded:
        return "ADCT"
    amendment = re.search(r"emenda constitucional\s+(?:n[.ºo°]*\s*)?(\d+)\s*/\s*(\d{4})", folded)
    if amendment:
        return f"EMC:{amendment.group(1)}:{amendment.group(2)}"
    match = ACT.search(folded)
    if match:
        return f"{KIND[match.group(1)]}:{match.group(2).replace('.', '')}:{match.group(3)}"
    return next((act for name, act in NAMED.items() if folded.startswith(name)), None)


def article_of(provision: str) -> str | None:
    match = re.match(r"\s*art\.?\s*(\d+(?:\.\d+)?)(?:\s*[-–]\s*([A-Za-z]{1,2}))?", provision or "", re.I)
    if not match:
        return None
    return match.group(1).replace(".", "") + ("-" + match.group(2).upper() if match.group(2) else "")


# Words present in almost every article; they never confirm the subject by themselves.
GENERIC = {"direi", "pesso", "prazo", "legal", "norma", "previs", "aplic", "regim", "geral", "publi", "jurid",
           "efeit", "hipot", "proce", "dispo", "termo", "forma", "auton", "compe", "obrig", "dever"}


def subject_support(subject: str, body: str) -> tuple[list[str], list[str]]:
    words = [w for w in re.findall(r"[a-z]+", fold(subject)) if len(w) >= 5 and w not in STOP]
    stems = list(dict.fromkeys(w[:max(5, len(w) - 3)] for w in words))
    text = fold(body)
    found = [s for s in stems if s in text]
    return found, stems


def subject_confirmed(found: list[str], stems: list[str]) -> bool:
    specific = [s for s in found if s[:5] not in GENERIC]
    return len(found) >= (1 if len(stems) <= 2 else 2) and bool(specific)


def last_check(entry: dict) -> dict:
    """Latest reading of the official text, in either place the catalogues keep it."""
    verified = entry.get("verified", {})
    return max((verified, verified.get("reconfirmed") or {}), key=lambda item: str(item.get("on") or ""))


def later_changes(body: str, since: str) -> list[str]:
    """Amendment marks in the article dated after the last reading."""
    found = []
    for mark in re.findall(r"\((?:[^()]|\([^()]*\))*\)", body):
        dates = [f"{int(y):04d}-{int(m):02d}-{int(d):02d}" for d, m, y in MARK_DATE.findall(mark)]
        if any(day > since for day in dates):
            found.append(re.sub(r"\s+", " ", mark))
    return list(dict.fromkeys(found))


def candidates(catalogs: dict[str, list[dict]], today: date, soon_days: int) -> list[tuple[str, dict]]:
    """Expired first, then about to expire, then never verified."""
    rows = []
    for name, authorities in catalogs.items():
        for entry in authorities:
            if entry["kind"] not in LEGISLATION or entry.get("status") in {"sem_vigencia", "revogado"}:
                continue
            state = freshness(entry, today)
            expires = state["expires_on"] or ""
            if state["state"] == "never_verified":
                rows.append((2, "", name, entry))
            elif state["state"] == "expired":
                rows.append((0, expires, name, entry))
            elif (date.fromisoformat(expires) - today).days <= soon_days:
                rows.append((1, expires, name, entry))
    rows.sort(key=lambda row: (row[0], row[1], row[3]["id"]))
    return [(name, entry) for _, _, name, entry in rows]


def recheck(entry: dict, cache: Path, read: bool = False) -> tuple[dict | None, dict | None]:
    act, article = act_for(entry.get("law", "")), article_of(entry.get("provision", ""))
    if not act or not article:
        return None, {"id": entry["id"], "problem": "norma_ou_artigo_nao_identificado", "law": entry.get("law"), "provision": entry.get("provision")}
    try:
        record = load_act(cache, act)
    except (OSError, ValueError, KeyError) as error:
        return None, {"id": entry["id"], "problem": "norma_nao_capturada", "detail": f"{act}: {error}"}
    body = article_text(record["text"], article)
    if body is None:
        return None, {"id": entry["id"], "problem": "artigo_nao_localizado", "detail": f"{act} art. {article}"}
    found, stems = subject_support(entry.get("subject", ""), body)
    previous = last_check(entry)
    renewing = bool(entry.get("verified", {}).get("located"))
    if renewing and record["text_hash"] != previous.get("capture_text_hash"):
        changes = later_changes(body, str(previous.get("on") or ""))
        if changes and not read:
            return None, {"id": entry["id"], "problem": "alterado_depois_da_conferencia", "last_read_on": previous.get("on"),
                          "changes": changes[:8], "subject": entry.get("subject")}
    if not renewing and not subject_confirmed(found, stems):
        return None, {"id": entry["id"], "problem": "assunto_nao_confere", "subject": entry.get("subject"),
                      "matched": found, "found": re.sub(r"\s+", " ", body)[:300]}
    meta = record["meta"]
    report = article_report(record["text"], article)
    if meta.get("legal_force") == "NotInForce" or meta.get("revoked_by"):
        status, note = "sem_vigencia", "Norma marcada sem vigência no normas.leg.br; usar somente para fatos anteriores, com análise intertemporal."
    elif report.get("whole_article_revoked_or_vetoed"):
        status, note = "revogado", None
    else:
        status, note = "localizado_no_texto_oficial", (ORIGINAL_NOTE if (meta.get("text_version") or "") != "Current" else None)
    recent = list(dict.fromkeys(m["text"] for m in report.get("markers", [])
                                if m.get("year") and int(m["year"]) >= RECENT_MARKER_YEAR))[:4]
    # A renewal keeps the reviewed note; only the reading date and the portal data change.
    note = entry.get("status_note") if renewing and status == entry.get("status") else note
    updated = dict(entry, status=status, status_note=note, recent_wording_markers=recent, official_url=meta.get("page_url") or entry["official_url"],
                   verified={"method": "normas_leg_br_http_capture", "on": record["accessed_on"], "located": True,
                             "source_url": record["source_url"], "capture_text_hash": record["text_hash"],
                             "legal_force": meta.get("legal_force"), "text_version": meta.get("text_version"),
                             **({} if renewing else {"subject_terms_matched": found})})
    return updated, None


def revalidate(cache: Path, report: Path) -> dict:
    """Offline second pass over entries confirmed by this script, with the stricter subject rule."""
    import subprocess
    original = {a["id"]: a for a in json.loads(subprocess.run(
        ["git", "show", "HEAD:" + CATALOG.relative_to(ROOT).as_posix()], cwd=ROOT, capture_output=True, text=True, check=True).stdout)["authorities"]}
    data = json.loads(CATALOG.read_text(encoding="utf-8"))
    reverted = []
    for index, entry in enumerate(data["authorities"]):
        matched = entry.get("verified", {}).get("subject_terms_matched")
        if matched is None or original.get(entry["id"], {}).get("status") != "pendente_conferencia_oficial":
            continue
        record = load_act(cache, act_for(entry["law"]))
        body = article_text(record["text"], article_of(entry["provision"])) or ""
        found, stems = subject_support(entry.get("subject", ""), body)
        if not subject_confirmed(found, stems):
            data["authorities"][index] = original[entry["id"]]
            reverted.append({"id": entry["id"], "subject": entry.get("subject"), "matched": found})
    CATALOG.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    result = {"reverted_to_pending": reverted}
    report.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return result


def scan_changes(catalogs: dict[str, list[dict]], cache: Path) -> tuple[list[dict], list[str]]:
    """Every article already read, compared with today's text: an amendment is not left waiting for the expiry date."""
    rows = [(name, entry, act_for(entry.get("law", "")), article_of(entry.get("provision", "")))
            for name, authorities in catalogs.items() for entry in authorities
            if entry["kind"] in LEGISLATION and entry.get("verified", {}).get("located")]

    def read(act: str) -> tuple[str, str | None]:
        try:
            return act, load_act(cache, act)["text"]
        except (OSError, ValueError, KeyError):
            return act, None

    with ThreadPoolExecutor(3) as pool:
        texts = dict(pool.map(read, sorted({act for _, _, act, article in rows if act and article})))
    changed = []
    for name, entry, act, article in rows:
        body = article_text(texts.get(act or "") or "", article) if article else None
        since = str(last_check(entry).get("on") or "")
        changes = later_changes(body, since) if body and since else []
        if changes:
            changed.append({"id": entry["id"], "problem": "alterado_depois_da_conferencia", "last_read_on": since, "changes": changes[:8],
                            "subject": entry.get("subject"), "catalog": name})
    return changed, sorted(act for act, text in texts.items() if text is None)


def render(catalog: dict, compact: bool) -> str:
    """Each catalogue keeps its layout (the labour one has one entry per line), so a renewal shows only what changed."""
    if not compact:
        return json.dumps(catalog, ensure_ascii=False, indent=2) + "\n"
    parts = []
    for key, value in catalog.items():
        if isinstance(value, list):
            rows = ",\n".join("  " + json.dumps(row, ensure_ascii=False) for row in value)
            parts.append(f" {json.dumps(key)}: [\n{rows}\n ]")
        else:
            parts.append(f" {json.dumps(key)}: " + json.dumps(value, ensure_ascii=False))
    return "{\n" + ",\n".join(parts) + "\n}\n"


def markdown(result: dict) -> str:
    lines = [f"## Reconferência do catálogo — {result['checked_on']}", "",
             f"Fila: {result['queue']}; examinadas: {result['examined']}; conferidas: {result['located']}; alteradas depois da última leitura: "
             f"{len(result['changed'])}; não conferidas: {len(result['problems'])}.", ""]
    lines += [f"- [ ] `{row['id']}`: {'; '.join(row['changes'])} (última leitura em {row['last_read_on']})" for row in result["changed"]]
    lines += [f"- `{row['id']}`: {row['problem']}" for row in result["problems"][:40]]
    if result["unread_acts"]:
        lines += ["", "Normas não lidas nesta rodada: " + ", ".join(result["unread_acts"]) + "."]
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Reconfere autoridades legislativas pendentes no texto oficial")
    parser.add_argument("--cache", type=Path, default=Path(".intake-cache"))
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--apply", action="store_true", help="grava as entradas conferidas no catálogo")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--soon-days", type=int, default=45, help="inclui as que vencem nesse prazo")
    parser.add_argument("--confirm", nargs="+", metavar="ID", default=[],
                        help="só estas entradas, cuja alteração já foi lida e refletida no catálogo por quem confere")
    parser.add_argument("--scan-changes", action="store_true", help="compara também o que ainda está na validade")
    parser.add_argument("--markdown", type=Path, help="resumo para a issue semanal")
    parser.add_argument("--revalidate", action="store_true", help="segunda passagem offline (cache) com a regra de assunto estrita")
    args = parser.parse_args()
    if args.revalidate:
        print(json.dumps({"reverted": len(revalidate(args.cache.resolve(), args.report)["reverted_to_pending"])}))
        return 0
    data = {name: json.loads(path.read_text(encoding="utf-8")) for name, path in CATALOGS.items()}
    today = date.today()
    queue = candidates({name: catalog["authorities"] for name, catalog in data.items()}, today, args.soon_days)
    if args.confirm:
        queue = [(name, entry) for name, catalog in data.items() for entry in catalog["authorities"] if entry["id"] in args.confirm]
    pending = queue[:args.limit]
    updates, problems = {}, []
    for index, (name, entry) in enumerate(pending, 1):
        updated, problem = recheck(entry, args.cache.resolve(), read=bool(args.confirm))
        if updated:
            updates[name, entry["id"]] = updated
        else:
            problems.append(dict(problem or {}, catalog=name))
        if index % 25 == 0:
            print(f"{index}/{len(pending)} conferidas: {len(updates)} localizadas, {len(problems)} pendentes", file=sys.stderr)
    if args.apply and updates:
        for name, catalog in data.items():
            catalog["authorities"] = [updates.get((name, a["id"]), a) for a in catalog["authorities"]]
            CATALOGS[name].write_text(render(catalog, compact=name == "labor"), encoding="utf-8")
    scanned, unread = scan_changes({name: catalog["authorities"] for name, catalog in data.items()}, args.cache.resolve()) if args.scan_changes else ([], [])
    changed = {(p["catalog"], p["id"]): p for p in [*scanned, *(p for p in problems if p["problem"] == "alterado_depois_da_conferencia")]}
    result = {"checked_on": today.isoformat(), "queue": len(queue), "examined": len(pending), "located": len(updates),
              "changed": list(changed.values()), "unread_acts": unread,
              "still_pending": len(problems), "problems": [p for p in problems if p["problem"] != "alterado_depois_da_conferencia"]}
    if args.markdown:
        args.markdown.write_text(markdown(result), encoding="utf-8")
    args.report.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k not in {"problems", "changed"}} | {"changed": len(result["changed"])}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
