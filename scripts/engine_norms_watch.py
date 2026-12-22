"""Vigia das normas aplicadas pelos motores: compara o artigo lido com o texto oficial de hoje.

    python scripts/engine_norms_watch.py --cache .intake-cache --report normas.json
    python scripts/engine_norms_watch.py --cache .intake-cache --accept limitation_checker:LEI:5172:1966:174

Sem opções, confere e sai com 1 se algum artigo mudou, sumiu ou perdeu a expressão que sustenta a regra do
motor; com 3 se alguma norma não pôde ser lida (falha de rede não é "sem mudança"). `--accept` regrava o hash
e a data: usar só depois de ler a mudança e conferir ou corrigir o motor. `--accept all` serve ao registro inicial.

Limites: normas que o portal só publica na redação original (`text_version: Original`) não mostram alteração
posterior, e precedentes não são vigiados aqui (fila de catalog_status.py --queue).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from catalog_intake import article_text, fold, load_act  # noqa: E402

NORMS = ROOT / "skills" / "legal-process-parser" / "references" / "engine_norms.json"
MARKER = re.compile(r"\((?:[^()]|\([^()]*\))*\b(?:Lei|Decreto|Emenda|Medida)\b(?:[^()]|\([^()]*\))*\)")


def key(norm: dict) -> str:
    return f"{norm['engine']}:{norm['act']}:{norm['article']}"


def article_hash(body: str) -> str:
    return hashlib.sha256(fold(body).strip().encode("utf-8")).hexdigest()


def markers(body: str) -> list[str]:
    return list(dict.fromkeys(re.sub(r"\s+", " ", m) for m in MARKER.findall(body)))


def compare(norm: dict, record: dict) -> dict | None:
    """None quando o artigo é o mesmo que foi lido; senão, o que mudou."""
    body = article_text(record["text"], norm["article"])
    row = {"id": key(norm), "rule": norm["rule"]}
    if body is None:
        return dict(row, problem="artigo_nao_localizado")
    missing = [term for term in norm["expect"] if fold(term) not in fold(body)]
    if missing:
        return dict(row, problem="regra_sem_apoio_no_texto", missing=missing, found=re.sub(r"\s+", " ", body)[:400])
    if article_hash(body) != norm["text_hash"]:
        new = [m for m in markers(body) if m not in norm.get("markers", [])]
        return dict(row, problem="texto_mudou", read_on=norm["read_on"], new_markers=new, found=re.sub(r"\s+", " ", body)[:400])
    return None


def check(norms: list[dict], cache: Path) -> dict:
    acts = list(dict.fromkeys(norm["act"] for norm in norms))

    def read(act: str) -> tuple[str, dict | None, str]:
        try:
            return act, load_act(cache, act), ""
        except (OSError, ValueError, KeyError) as error:
            return act, None, str(error)

    with ThreadPoolExecutor(3) as pool:
        texts = {act: (record, error) for act, record, error in pool.map(read, acts)}
    changed = [row for norm in norms if texts[norm["act"]][0] for row in [compare(norm, texts[norm["act"]][0])] if row]
    unread = [{"act": act, "error": error[:200]} for act, (record, error) in texts.items() if record is None]
    return {"checked_on": date.today().isoformat(), "provisions": len(norms), "changed": changed, "unread": unread,
            "original_text_only": sorted({norm["act"] for norm in norms if norm["text_version"] != "Current"})}


def accept(data: dict, wanted: list[str], cache: Path) -> list[str]:
    done = []
    for norm in data["norms"]:
        if "all" not in wanted and key(norm) not in wanted:
            continue
        record = load_act(cache, norm["act"])
        body = article_text(record["text"], norm["article"])
        missing = [term for term in norm["expect"] if body is None or fold(term) not in fold(body)]
        if body is None or missing:
            raise ValueError(f"{key(norm)}: o texto oficial não sustenta a regra registrada ({', '.join(missing) or 'artigo não localizado'}); corrigir o motor e o registro")
        norm.update(text_hash=article_hash(body), markers=markers(body), text_version=record["meta"].get("text_version") or "",
                    source_url=record["source_url"], read_on=record["accessed_on"][:10])
        done.append(key(norm))
    unknown = [item for item in wanted if item != "all" and item not in done]
    if unknown:
        raise ValueError("Dispositivo não registrado: " + ", ".join(unknown))
    return done


def markdown(result: dict) -> str:
    lines = [f"## Normas dos motores de cálculo — {result['checked_on']}", "",
             f"{result['provisions']} dispositivos; {len(result['changed'])} com mudança; {len(result['unread'])} norma(s) não lida(s).", ""]
    for row in result["changed"]:
        detail = "; ".join(row.get("new_markers") or row.get("missing") or []) or "ver o texto"
        lines.append(f"- [ ] `{row['id']}` ({row['problem']}): {row['rule']}. {detail}")
    lines += [f"- [ ] `{row['act']}` não lida: {row['error']}" for row in result["unread"]]
    if result["original_text_only"]:
        lines += ["", "Só na redação original (alteração posterior não aparece; conferir à mão): " + ", ".join(result["original_text_only"]) + "."]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compara as normas aplicadas pelos motores com o texto oficial")
    parser.add_argument("--norms", type=Path, default=NORMS)
    parser.add_argument("--cache", type=Path, default=Path(".intake-cache"))
    parser.add_argument("--report", type=Path)
    parser.add_argument("--markdown", type=Path)
    parser.add_argument("--accept", nargs="+", metavar="MOTOR:ATO:ARTIGO")
    args = parser.parse_args(argv)
    data = json.loads(args.norms.read_text(encoding="utf-8"))
    if args.accept:
        try:
            done = accept(data, args.accept, args.cache.resolve())
        except (OSError, ValueError) as error:
            print(json.dumps({"error": str(error)}, ensure_ascii=False))
            return 2
        args.norms.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(json.dumps({"accepted": len(done)}))
        return 0
    result = check(data["norms"], args.cache.resolve())
    if args.report:
        args.report.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    if args.markdown:
        args.markdown.write_text(markdown(result), encoding="utf-8")
    print(json.dumps({"provisions": result["provisions"], "changed": [r["id"] for r in result["changed"]], "unread": [r["act"] for r in result["unread"]]}, ensure_ascii=False))
    return 1 if result["changed"] else 3 if result["unread"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
