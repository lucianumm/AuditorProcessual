"""Apuração de jornada a partir de ponto.csv, dia a dia, com a fonte de cada dia.

    python scripts/timesheet.py ponto.csv --clt [--saida PASTA]
    python scripts/timesheet.py ponto.csv --regra regra.json [--saida PASTA]

ponto.csv (vírgula ou ponto e vírgula; modelo em templates/ponto.csv):
    data;entrada1;saida1;entrada2;saida2;entrada3;saida3;situacao;fonte;origem
Saída menor que a entrada passa para o dia seguinte. "fonte" é obrigatória em toda linha
(folha, página, relato). "situacao": trabalhado, folga, descanso trabalhado, feriado
trabalhado, afastamento, férias, desconhecido; vazia com marcações vale "trabalhado".

O cálculo é o de labor_ledger.py, com a regra fornecida: --regra (objeto de regra do
schema labor_ledger, sem id, relação e período) ou --clt, os parâmetros da CLT urbana
escolhidos por quem pede (8h por dia; por semana, 44h até 15/12/2026, 42h desde 16/12/2026
e 40h desde 16/12/2027, EC 141/2026, art. 6º; intervalo de 1h acima de 6h, art. 71;
interjornada de 11h, art. 66; noturno 22h–5h com hora de 52min30s e prorrogação, art.
73 e Súmula 60, II). Norma coletiva, 12x36, turnos de revezamento e o intervalo de 15
minutos entre 4h e 6h não entram no preset: conferir no caso. Acrescenta o turno de
cada dia, domingos trabalhados e, por mês, o indício de alternância de turnos com
horário diurno e noturno (OJ 360 SDI-1), que é indício para exame, não conclusão.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
import unicodedata
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

try:
    from .engine_norms import dated
    from .labor_ledger import apportion_workdays
except ImportError:
    from engine_norms import dated
    from labor_ledger import apportion_workdays

WEEKDAYS = ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo")
STATUS = {"trabalhado": "worked", "trabalhada": "worked", "descanso trabalhado": "rest_day_worked",
          "folga trabalhada": "rest_day_worked", "feriado trabalhado": "rest_day_worked", "dsr trabalhado": "rest_day_worked",
          "folga": "rest", "descanso": "rest", "dsr": "rest", "feriado": "rest", "compensado": "rest",
          "afastamento": "leave", "ferias": "leave", "atestado": "leave", "licenca": "leave", "falta": "leave",
          "desconhecido": "unknown"}
# EC 141/2026, art. 6º (publicada em 16/10/2026): 42h dois meses depois; 40h um ano após esse prazo.
EC_141 = "EC 141/2026, art. 6º"
WEEKLY_PHASES = [{"from": "2026-12-16", "weekly_limit_minutes": "2520", "id": "REGRA-42H", "norm": f"{EC_141}, I"},
                 {"from": "2027-12-16", "weekly_limit_minutes": "2400", "id": "REGRA-40H", "norm": f"{EC_141}, II"}]
CLT_NORMS = ["CLT art. 58", "CLT art. 59", "CLT art. 66", "CLT art. 71", "CLT art. 73", "TST Súmula 60, II"]


def _fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)).strip().lower()


def clt_rule(offset: str = "-03:00") -> dict[str, Any]:
    return {"norm_ids": CLT_NORMS, "daily_limit_minutes": "480", "weekly_limit_minutes": "2640", "week_start": 0,
            "limit_basis": "legal", "night_window": {"start": "22:00", "end": "05:00", "unit_minutes": "52.5",
                                                     "extension": "after_full_window"},
            "night_reduction": True, "intrajornada": {"threshold_minutes": "360", "min_break_minutes": "60"},
            "interjornada_min_minutes": "660", "workplace_utc_offset": offset,
            "weekly_phases": WEEKLY_PHASES,
            "reason": "Parâmetros da CLT urbana escolhidos por quem pediu (arts. 58, 66, 71 e 73; Súmula 60, II; EC 141/2026); "
                      "conferir norma coletiva, regime especial e período antes de usar."}


def _date(value: str, line: int) -> date:
    value = value.strip()
    try:
        if re.match(r"^\d{4}-\d{2}-\d{2}$", value):
            return date.fromisoformat(value)
        d, m, y = (int(p) for p in value.split("/"))
        return date(y + 2000 if y < 100 else y, m, d)
    except ValueError as error:
        raise ValueError(f"Linha {line}: data inválida '{value}'") from error


def _clock(value: str, line: int) -> tuple[int, int]:
    match = re.match(r"^(\d{1,2})[:h](\d{2})$", value.strip())
    if not match or int(match.group(1)) > 23 or int(match.group(2)) > 59:
        raise ValueError(f"Linha {line}: horário inválido '{value}'")
    return int(match.group(1)), int(match.group(2))


def read_csv(text: str) -> list[dict[str, Any]]:
    sample = text.splitlines()[0] if text.strip() else ""
    delimiter = ";" if sample.count(";") >= sample.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    rows = []
    for number, raw in enumerate(reader, start=2):
        row = {_fold(k or ""): (v or "").strip() for k, v in raw.items()}
        if not any(row.values()) or row.get("data", "").startswith("#"):
            continue
        work_day = _date(row.get("data", ""), number)
        marks = []
        for index in range(1, 7):
            start, end = row.get(f"entrada{index}", ""), row.get(f"saida{index}", "")
            if not start and not end:
                continue
            if not start or not end:
                raise ValueError(f"Linha {number}: entrada{index} sem saída correspondente (ou o inverso)")
            marks.append((_clock(start, number), _clock(end, number)))
        status_text = _fold(row.get("situacao", ""))
        if status_text and status_text not in STATUS:
            raise ValueError(f"Linha {number}: situação desconhecida '{row.get('situacao')}'")
        status = STATUS.get(status_text) or ("worked" if marks else "unknown")
        if not row.get("fonte"):
            raise ValueError(f"Linha {number}: fonte obrigatória (documento e página, ou relato)")
        origin = "client" if _fold(row.get("origem", "")) in {"cliente", "relato", "client"} else "document"
        rows.append({"line": number, "date": work_day, "marks": marks, "status": status, "source": row["fonte"], "origin": origin})
    if not rows:
        raise ValueError("ponto.csv sem linhas")
    return rows


def _intervals(row: dict[str, Any], offset: str) -> list[dict[str, str]]:
    intervals, cursor = [], datetime.combine(row["date"], datetime.min.time())
    for (sh, sm), (eh, em) in row["marks"]:
        start = datetime.combine(cursor.date(), datetime.min.time()).replace(hour=sh, minute=sm)
        if start < cursor:
            start += timedelta(days=1)
        end = start.replace(hour=eh, minute=em)
        if end <= start:
            end += timedelta(days=1)
        intervals.append({"start": start.isoformat() + offset, "end": end.isoformat() + offset})
        cursor = end
    return intervals


def _hm(value: Any) -> str:
    if value is None:
        return "—"
    total = int(Decimal(str(value)).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    return f"{total // 60}:{total % 60:02d}"


def _shift(first_hour: int) -> str:
    return "manhã" if 5 <= first_hour < 13 else ("tarde" if 13 <= first_hour < 22 else "noite")


def _phase_rules(rule: dict[str, Any], first: date, last: date) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Uma regra por fase do limite semanal, trocada na primeira semana inteira após a data da norma.

    A semana que contém a data fica no limite anterior (conta menor) e sai em transition_weeks com as duas contas."""
    base = {k: v for k, v in rule.items() if k != "weekly_phases"}
    base.update(id="REGRA", relationship_id="REL")
    segments, transitions, current, start = [], [], base, first
    for phase in rule.get("weekly_phases") or []:
        effective = date.fromisoformat(phase["from"])
        monday = effective - timedelta(days=(effective.weekday() - base["week_start"]) % 7)
        switch = effective if monday == effective else monday + timedelta(days=7)
        if monday != effective:
            transitions.append({"week_start": monday.isoformat(), "from": phase["from"], "new_limit": phase["weekly_limit_minutes"], "norm": phase["norm"]})
        if switch > start:
            segments.append(dict(current, period_start=start.isoformat(), period_end=(switch - timedelta(days=1)).isoformat()))
            start = switch
        current = dict(base, id=phase["id"], weekly_limit_minutes=phase["weekly_limit_minutes"], norm_ids=[*base["norm_ids"], phase["norm"]])
    end = last + timedelta(days=1)
    if start <= end:
        segments.append(dict(current, period_start=start.isoformat(), period_end=end.isoformat()))
    used = [s for s in segments if s["period_start"] <= last.isoformat()]
    return used, transitions


def _ec141_findings(days: list[dict[str, Any]], transitions: list[dict[str, Any]], rules: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[str], list[str]]:
    """Semana de transição com as duas contas, semanas com menos de dois descansos e avisos da EC 141/2026."""
    weeks: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for day in days:
        current = date.fromisoformat(day["date"])
        weeks[(current - timedelta(days=current.weekday())).isoformat()].append(day)
    both = []
    for item in transitions:
        rows = [d for d in weeks.get(item["week_start"], []) if d["status"] == "worked" and d.get("legal_minutes") is not None]
        if rows:
            total, daily = (sum((Decimal(str(d[k] or 0)) for d in rows), Decimal(0)) for k in ("legal_minutes", "daily_excess_minutes"))
            both.append({"week_start": item["week_start"], "new_limit_from": item["from"], "norm": item["norm"], "new_weekly_limit_minutes": item["new_limit"],
                         "additional_weekly_minutes_with_new_limit": str(max(Decimal(0), total - Decimal(item["new_limit"]) - daily))})
    start = WEEKLY_PHASES[0]["from"]
    short = [week for week, rows in sorted(weeks.items()) if week >= start and sum(d["status"] in {"worked", "rest_day_worked"} for d in rows) >= 6]
    notes = []
    if any(d["date"] >= start for d in days):
        notes.append("EC 141/2026: conferir norma coletiva (art. 7º, § 2º da CF e art. 7º da EC), empregado de nível superior com salário acima de 2,5 tetos "
                     "do RGPS (art. 8º) e contrato com a administração pública (art. 9º), que têm regra própria.")
        for rule in rules:
            limit = next((p["weekly_limit_minutes"] for p in reversed(WEEKLY_PHASES) if rule["period_end"] >= p["from"]), None)
            if limit and rule["id"] == "REGRA" and Decimal(rule["weekly_limit_minutes"]) > Decimal(limit) and not any(p["week_start"] <= rule["period_end"] for p in transitions):
                notes.append(f"A regra fornecida usa {Decimal(rule['weekly_limit_minutes']) / 60:g}h por semana em período no qual a EC 141/2026 limita a {Decimal(limit) / 60:g}h.")
    if both:
        notes.append("Semana em que o limite semanal mudou: a apuração usa o limite anterior; a conta com o novo está em transition_weeks.")
    if short:
        notes.append(f"Menos de dois descansos na semana (CF, art. 7º, XV, desde 16/12/2026) em {len(short)} semana(s): {', '.join(short)}.")
    return both, short, notes


@dated("timesheet")
def apportion(rows: list[dict[str, Any]], rule: dict[str, Any]) -> dict[str, Any]:
    offset = rule.get("workplace_utc_offset") or "-03:00"
    first, last = min(r["date"] for r in rows), max(r["date"] for r in rows)
    rules, transitions = _phase_rules(dict(rule, workplace_utc_offset=offset), first, last)
    days = [{"id": f"L{r['line']}", "relationship_id": "REL", "date": r["date"].isoformat(), "day_status": r["status"],
             "origin": r["origin"], "fact_ids": [f"ponto.csv:L{r['line']}"], "intervals": _intervals(r, offset) if r["marks"] else [],
             "reason": r["source"]} for r in rows]
    result = apportion_workdays({"schema_version": "1.0", "rules": rules, "days": days, "payroll": []})
    by_id = {d["id"]: d for d in result["days"]}
    out_days, months, sundays = [], defaultdict(lambda: {"shifts": set(), "night_days": 0, "day_days": 0}), []
    totals = defaultdict(Decimal)
    counters = defaultdict(int)
    for row in rows:
        computed = by_id[f"L{row['line']}"]
        worked = row["status"] in {"worked", "rest_day_worked"} and row["marks"]
        shift = _shift(row["marks"][0][0][0]) if worked else None
        night = Decimal(computed.get("night_minutes") or 0)
        if worked:
            month = months[row["date"].strftime("%Y-%m")]
            month["shifts"].add(shift)
            month["night_days" if night > 0 else "day_days"] += 1
            if row["date"].weekday() == 6:
                sundays.append(row["date"].isoformat())
        for key in ("physical_minutes", "legal_minutes", "night_minutes", "daily_excess_minutes", "rest_day_work_minutes",
                    "intrajornada_shortfall_minutes", "interjornada_shortfall_minutes"):
            if computed.get(key) is not None:
                totals[key] += Decimal(computed[key])
        for key in ("intrajornada_shortfall_minutes", "interjornada_shortfall_minutes"):
            if computed.get(key) and Decimal(computed[key]) > 0:
                counters[key] += 1
        out_days.append({"line": row["line"], "date": row["date"].isoformat(), "weekday": WEEKDAYS[row["date"].weekday()],
                         "marks": "; ".join(f"{a[0]:02d}:{a[1]:02d}–{b[0]:02d}:{b[1]:02d}" for a, b in row["marks"]) or "—",
                         "status": row["status"], "shift": shift, "source": row["source"], "origin": row["origin"],
                         **{k: computed.get(k) for k in ("physical_minutes", "legal_minutes", "night_minutes", "break_minutes",
                                                         "intrajornada_shortfall_minutes", "interjornada_gap_minutes",
                                                         "interjornada_shortfall_minutes", "daily_excess_minutes",
                                                         "rest_day_work_minutes")}})
    alternation = []
    for month, data in sorted(months.items()):
        hint = len(data["shifts"]) >= 2 and data["night_days"] > 0 and data["day_days"] > 0
        alternation.append({"month": month, "shifts": sorted(data["shifts"]), "days_with_night_minutes": data["night_days"],
                            "days_without_night_minutes": data["day_days"], "alternation_hint": hint})
    weekly_extra = sum((Decimal(w["additional_weekly_minutes"]) for w in result["weeks"] if w.get("additional_weekly_minutes")), Decimal(0))
    transition_weeks, short_rest, ec141_notes = _ec141_findings(out_days, transitions, rules)
    return {"schema_version": "1.0", "rule": rules[0], "rules": rules, "period": {"first": first.isoformat(), "last": last.isoformat()},
            "days": out_days, "weeks": result["weeks"], "sundays_worked": sundays, "alternation": alternation,
            "transition_weeks": transition_weeks, "weeks_with_less_than_two_rest_days": short_rest,
            "totals": {**{k: str(v) for k, v in totals.items()}, "additional_weekly_minutes": str(weekly_extra),
                       "days_with_intrajornada_shortfall": counters["intrajornada_shortfall_minutes"],
                       "days_with_interjornada_shortfall": counters["interjornada_shortfall_minutes"]},
            "status": result["status"],
            "notes": ["Cálculo com a regra fornecida; não certifica enquadramento jurídico.",
                      "Indício de alternância (OJ 360 SDI-1) exige exame do regime e da prova; não é conclusão.",
                      "Intervalo de 15 minutos entre 4h e 6h (art. 71, § 1º) não é apurado pelo preset.", *ec141_notes]}


def timesheet_markdown(result: dict[str, Any]) -> str:
    totals = result["totals"]
    lines = ["# Apuração de jornada (ponto.csv)", "",
             f"Período {result['period']['first']} a {result['period']['last']} · regra: {', '.join(dict.fromkeys(n for r in result['rules'] for n in r['norm_ids']))}",
             "Limite semanal: " + "; ".join(f"{Decimal(r['weekly_limit_minutes']) / 60:g}h de {r['period_start']} a {min(r['period_end'], result['period']['last'])}"
                                            for r in result["rules"]),
             f"Trabalhado {_hm(totals.get('physical_minutes'))} · computado {_hm(totals.get('legal_minutes'))} · noturno "
             f"{_hm(totals.get('night_minutes'))} · excesso diário {_hm(totals.get('daily_excess_minutes'))} · semanal adicional "
             f"{_hm(totals.get('additional_weekly_minutes'))} · descanso trabalhado {_hm(totals.get('rest_day_work_minutes'))}",
             f"Intervalo intrajornada suprimido em {totals['days_with_intrajornada_shortfall']} dia(s) "
             f"({_hm(totals.get('intrajornada_shortfall_minutes'))}) · interjornada abaixo do mínimo em "
             f"{totals['days_with_interjornada_shortfall']} dia(s) ({_hm(totals.get('interjornada_shortfall_minutes'))})",
             f"Domingos trabalhados: {len(result['sundays_worked'])}" + (f" ({', '.join(result['sundays_worked'])})" if result["sundays_worked"] else ""),
             "", "| Linha | Data | Dia | Marcações | Trabalhado | Noturno | Intervalo | Supressão intervalo | Interjornada | "
                 "Supressão interjornada | Excesso diário | Turno | Fonte |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for d in result["days"]:
        lines.append(f"| {d['line']} | {d['date']} | {d['weekday']} | {d['marks']} | {_hm(d['physical_minutes'])} | {_hm(d['night_minutes'])} | "
                     f"{_hm(d['break_minutes'])} | {_hm(d['intrajornada_shortfall_minutes'])} | {_hm(d['interjornada_gap_minutes'])} | "
                     f"{_hm(d['interjornada_shortfall_minutes'])} | {_hm(d['daily_excess_minutes'])} | {d['shift'] or '—'} | "
                     f"{d['source'].replace('|', '/')} |")
    lines += ["", "## Turnos por mês (indício para OJ 360 SDI-1)", "", "| Mês | Turnos | Dias com noturno | Dias sem noturno | Indício |",
              "|---|---|---|---|---|"]
    lines += [f"| {a['month']} | {', '.join(a['shifts'])} | {a['days_with_night_minutes']} | {a['days_without_night_minutes']} | "
              f"{'sim' if a['alternation_hint'] else 'não'} |" for a in result["alternation"]]
    lines += ["", *[f"> {n}" for n in result["notes"]], ""]
    return "\n".join(lines)


def run(csv_path: Path, rule: dict[str, Any], out_dir: Path | None = None) -> dict[str, Any]:
    result = apportion(read_csv(csv_path.read_text(encoding="utf-8-sig")), rule)
    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "apuracao_ponto.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        (out_dir / "apuracao_ponto.md").write_text(timesheet_markdown(result), encoding="utf-8")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Apuração de jornada a partir de ponto.csv, com fonte por dia")
    parser.add_argument("ponto", type=Path)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--clt", action="store_true", help="Parâmetros da CLT urbana (escolha de quem pede)")
    group.add_argument("--regra", type=Path, help="Regra em JSON (schema labor_ledger, sem id, relação e período)")
    parser.add_argument("--saida", type=Path, help="Pasta para apuracao_ponto.md/.json")
    args = parser.parse_args(argv)
    try:
        rule = clt_rule() if args.clt else json.loads(args.regra.read_text(encoding="utf-8-sig"))
        result = run(args.ponto, rule, args.saida)
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False))
        return 2
    print(json.dumps({k: v for k, v in result.items() if k != "days"}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
