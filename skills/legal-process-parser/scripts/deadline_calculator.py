"""Calculadora determinística de prazos processuais brasileiros (CPC, CLT, JEC/JEF, CPP/LEP, RJ e Eleitoral).

Inclui Páscoa gregoriana exata, feriados nacionais (inclusive 20/11 — Lei 14.759/2023 a partir de 2024),
recesso forense (CPC art. 220 / CLT art. 775-A), DJe, portal eletrônico (Lei 11.419/2006), citação no
Domicílio Judicial Eletrônico (Res. CNJ 455/2022 / art. 246 CPC), vedação da dobra em autos eletrônicos
(CPC art. 229 § 2º) e prorrogação por indisponibilidade do sistema (Lei 11.419 art. 10 § 2º / Lei 14.939/2024).

Onde a contagem é controvertida ou depende de prova, a data principal é a menor (safe_deadline = dies_ad_quem) e as
demais saem em alternatives, cada uma com o fundamento e o que precisa ser comprovado.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, timedelta
from pathlib import Path

try:
    from .engine_norms import dated
    from .spec_fields import iso_date, reject_unknown, reject_unknown_items, require
except ImportError:
    from engine_norms import dated
    from spec_fields import iso_date, reject_unknown, reject_unknown_items, require

WEEKDAY_NAMES_PT = (
    "segunda-feira",
    "terça-feira",
    "quarta-feira",
    "quinta-feira",
    "sexta-feira",
    "sábado",
    "domingo",
)

BUSINESS_DAY_RITOS = {"civel", "trabalhista", "jec", "jef"}
CALENDAR_DAY_RITOS = {"penal", "execucao_penal", "recuperacao_judicial", "eleitoral", "material_decadencial"}
SUPPORTED_RITOS = BUSINESS_DAY_RITOS | CALENDAR_DAY_RITOS
SUPPORTED_INTIMATION_MODES = {"dje", "portal_eletronico", "djen_citacao", "in_person_or_hearing", "juntada"}
PREROGATIVES = {"fazenda_publica", "ministerio_publico", "defensoria_publica"}

SPEC_FIELDS = {
    "days", "base_date", "rito", "counting_mode", "intimation_mode", "process_medium", "multiplier", "prerogative",
    "own_statutory_deadline", "litisconsortes_dobra", "recipient_kind", "consultation_date", "confirmation_date",
    "djen_confirmed_start_rule", "local_holidays", "suspensions", "system_outage_on_start_or_end", "recesso_suspends",
    "court_calendar", "include_carnaval", "include_corpus_christi", "include_quinta_feira_santa",
    "include_dia_da_justica", "prorrogate_start", "electoral_period",
}
CALENDAR_FIELDS = {"include_carnaval", "include_corpus_christi", "include_quinta_feira_santa", "include_dia_da_justica"}

# Dobra por prerrogativa: só onde há previsão. "no" = vedada ou sem base; "disputed" = controvertida (fica fora da data
# principal e sai como alternativa). Par ausente da tabela = dobra prevista (CPC, arts. 180, 183 e 186; LC 80/1994).
PREROGATIVE_RULES: dict[tuple[str, str], tuple[str, str]] = {
    ("jef", "fazenda_publica"): ("no", "Lei 10.259/2001, art. 9º: sem prazo diferenciado para pessoa jurídica de direito público"),
    ("jec", "fazenda_publica"): ("no", "Lei 12.153/2009, art. 7º: sem prazo diferenciado para pessoa jurídica de direito público"),
    ("jef", "ministerio_publico"): ("disputed", "Juizado: aplicação da dobra do CPC, art. 180, é controvertida"),
    ("jec", "ministerio_publico"): ("disputed", "Juizado: aplicação da dobra do CPC, art. 180, é controvertida"),
    ("jef", "defensoria_publica"): ("disputed", "Juizado: dobra da LC 80/1994 (arts. 44, I, 89, I e 128, I) é controvertida nas Turmas Recursais"),
    ("jec", "defensoria_publica"): ("disputed", "Juizado: dobra da LC 80/1994 (arts. 44, I, 89, I e 128, I) é controvertida nas Turmas Recursais"),
    ("penal", "ministerio_publico"): ("no", "Matéria penal: o Ministério Público não tem prazo em dobro (CPC, art. 180, inaplicável)"),
    ("execucao_penal", "ministerio_publico"): ("no", "Matéria penal: o Ministério Público não tem prazo em dobro (CPC, art. 180, inaplicável)"),
    ("penal", "fazenda_publica"): ("no", "Matéria penal: CPC, art. 183, sem aplicação"),
    ("execucao_penal", "fazenda_publica"): ("no", "Matéria penal: CPC, art. 183, sem aplicação"),
    ("eleitoral", "ministerio_publico"): ("disputed", "Rito eleitoral: prazos próprios; a dobra do CPC é controvertida"),
    ("eleitoral", "fazenda_publica"): ("disputed", "Rito eleitoral: prazos próprios; a dobra do CPC é controvertida"),
    ("eleitoral", "defensoria_publica"): ("disputed", "Rito eleitoral: prazos próprios; conferir a dobra da LC 80/1994"),
    ("material_decadencial", "ministerio_publico"): ("no", "Prazo de direito material não se dobra por prerrogativa processual"),
    ("material_decadencial", "fazenda_publica"): ("no", "Prazo de direito material não se dobra por prerrogativa processual"),
    ("material_decadencial", "defensoria_publica"): ("no", "Prazo de direito material não se dobra por prerrogativa processual"),
}
# Litisconsortes com procuradores distintos em autos físicos (CPC, art. 229): ritos em que a dobra não se aplica.
LITISCONSORTES_NO_DOUBLE = {
    "trabalhista": "OJ 310 da SBDI-1/TST: a dobra do art. 229 do CPC não se aplica ao processo do trabalho",
    "jec": "Juizados: a dobra do art. 229 do CPC não se aplica (Enunciado 164 do FONAJE)",
    "jef": "Juizados: a dobra do art. 229 do CPC não se aplica ao rito",
    "penal": "Matéria penal: CPC, art. 229, sem aplicação",
    "execucao_penal": "Matéria penal: CPC, art. 229, sem aplicação",
    "eleitoral": "Rito eleitoral: prazos próprios; CPC, art. 229, sem aplicação",
    "material_decadencial": "Prazo de direito material não se dobra",
}


def easter_sunday(year: int) -> date:
    """Algoritmo gregoriano anônimo (Meeus/Jones/Butcher) em aritmética inteira exata."""
    if not isinstance(year, int) or isinstance(year, bool) or year < 1583 or year > 9999:
        raise ValueError("Ano deve ser inteiro entre 1583 e 9999")
    a = year % 19
    b = year // 100
    c = year % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = ((h + l - 7 * m + 114) % 31) + 1
    return date(year, month, day)


def national_holidays(
    year: int,
    *,
    include_dia_da_justica: bool = False,
    include_quinta_feira_santa: bool = False,
    include_carnaval: bool = False,
    include_corpus_christi: bool = False,
) -> dict[date, str]:
    """Feriados nacionais brasileiros e pontos forenses opcionais para o ano indicado."""
    easter = easter_sunday(year)
    holidays: dict[date, str] = {
        date(year, 1, 1): "Confraternização Universal (Lei 662/1949)",
        easter - timedelta(days=2): "Sexta-Feira Santa / Paixão de Cristo (Lei 9.093/1995 / Lei 5.010/1966)",
        date(year, 4, 21): "Tiradentes (Lei 662/1949)",
        date(year, 5, 1): "Dia Mundial do Trabalho (Lei 662/1949)",
        date(year, 9, 7): "Independência do Brasil (Lei 662/1949)",
        date(year, 10, 12): "Nossa Senhora Aparecida (Lei 6.802/1980)",
        date(year, 11, 2): "Finados (Lei 662/1949)",
        date(year, 11, 15): "Proclamação da República (Lei 662/1949)",
        date(year, 12, 25): "Natal (Lei 662/1949)",
    }
    if include_corpus_christi:
        holidays[easter + timedelta(days=60)] = "Corpus Christi (feriado local: comprovar o ato do tribunal)"
    if year >= 2024:
        holidays[date(year, 11, 20)] = "Dia Nacional de Zumbi e da Consciência Negra (Lei 14.759/2023)"
    if include_dia_da_justica:
        holidays[date(year, 12, 8)] = "Dia da Justiça (Decreto-Lei 8.292/1945 / Lei 5.010/1966, art. 62, IV)"
    if include_quinta_feira_santa:
        holidays[easter - timedelta(days=3)] = "Quinta-Feira Santa (Lei 5.010/1966, art. 62, II / calendário forense)"
    if include_carnaval:
        holidays[easter - timedelta(days=48)] = "Segunda-Feira de Carnaval (Lei 5.010/1966, art. 62, III / calendário forense)"
        holidays[easter - timedelta(days=47)] = "Terça-Feira de Carnaval (Lei 5.010/1966, art. 62, III / calendário forense)"
    return dict(sorted(holidays.items()))


def proof_dependent_days(year: int) -> dict[date, str]:
    """Dias sem expediente em muitos tribunais que não são feriado nacional: só contam com prova do ato local.

    STJ, AgInt no AREsp 2.245.430/SP e AgInt no AREsp 3.184.600/MG; CPC, art. 1.003, § 6º. Na Justiça Federal,
    a Lei 5.010/1966, art. 62, prevê parte deles.
    """
    easter = easter_sunday(year)
    return {
        easter - timedelta(days=48): "Segunda-feira de Carnaval",
        easter - timedelta(days=47): "Terça-feira de Carnaval",
        easter - timedelta(days=46): "Quarta-feira de Cinzas",
        easter - timedelta(days=4): "Quarta-feira Santa",
        easter - timedelta(days=3): "Quinta-feira Santa",
        easter + timedelta(days=60): "Corpus Christi",
        date(year, 10, 28): "Dia do Servidor Público",
        date(year, 12, 8): "Dia da Justiça",
    }


def _in_electoral_period(day: date) -> bool:
    """Do fim do prazo de registro (15/08) à diplomação (até 19/12) em ano de eleição (anos pares)."""
    return day.year % 2 == 0 and date(day.year, 8, 15) <= day <= date(day.year, 12, 19)


def _is_recesso_date(day: date) -> bool:
    return (day.month == 12 and day.day >= 20) or (day.month == 1 and day.day <= 20)


def _is_forensic_recess_expediente_closed(day: date) -> bool:
    """Recesso estrito sem expediente forense (20/12 a 06/01 — Lei 5.010/1966, art. 62, I / Res. CNJ 244/2016)."""
    return (day.month == 12 and day.day >= 20) or (day.month == 1 and day.day <= 6)


def _resolve_multiplier(spec: dict, rito: str, warnings: list[str]) -> tuple[int, tuple[int, str] | None]:
    """Multiplicador da data principal e, se controvertido, o multiplicador alternativo com o fundamento."""
    multiplier = spec.get("multiplier", 1)
    if multiplier not in {1, 2} or isinstance(multiplier, bool):
        raise ValueError("multiplier deve ser 1 ou 2")
    alternative = None
    if spec.get("litisconsortes_dobra"):
        blocked = LITISCONSORTES_NO_DOUBLE.get(rito)
        if blocked:
            warnings.append(f"Dobra por litisconsortes não aplicada. {blocked}.")
        else:
            multiplier = 2
    prerogative = spec.get("prerogative")
    if prerogative is not None and prerogative not in PREROGATIVES:
        raise ValueError(f"prerogative inválida: {prerogative!r}. Opções: {sorted(PREROGATIVES)}")
    if prerogative and spec.get("own_statutory_deadline"):
        warnings.append("Prazo próprio do ente (CPC, arts. 180, § 2º, 183, § 2º e 186, § 4º): sem dobra.")
    elif prerogative:
        status, basis = PREROGATIVE_RULES.get((rito, prerogative), ("yes", ""))
        if status == "yes":
            multiplier = 2
        else:
            warnings.append(f"Dobra por prerrogativa não aplicada à data principal. {basis}.")
            if status == "disputed" and multiplier == 1:
                alternative = (2, basis)
            if rito in {"penal", "execucao_penal"} and prerogative == "ministerio_publico":
                warnings.append("Agravo regimental no STJ: a Súmula 116/STJ prevê dobra para o Ministério Público, mas há decisões "
                                "que a afastam em matéria penal; conferir antes de contar com o prazo maior.")
    if spec.get("multiplier") == 2 and (PREROGATIVE_RULES.get((rito, prerogative or ""), ("", ""))[0] == "no" or rito == "material_decadencial"):
        warnings.append("multiplier=2 informado em hipótese sem previsão de dobra: conferir o fundamento.")
    return multiplier, alternative


@dated("deadline_calculator")
def calculate_deadline(spec: dict) -> dict:
    """Prazo processual com trilha diária; a data principal é a menor e as controvertidas saem em alternatives."""
    where = "Especificação de prazo"
    reject_unknown(spec, SPEC_FIELDS, where)
    require(spec, ("days", "base_date"), where)
    reject_unknown_items(spec.get("local_holidays"), {"date", "name"}, "local_holidays")
    reject_unknown_items(spec.get("suspensions"), {"start", "end", "reason"}, "suspensions")
    if spec.get("court_calendar"):
        reject_unknown(spec["court_calendar"], CALENDAR_FIELDS, "court_calendar")
    result = _compute_deadline(spec, {})
    if result["dies_ad_quem"] is None:
        return result
    notes = result.pop("_notes")
    alternatives: list[dict] = []

    def _alternative(options: dict, reason: str, requires: str) -> None:
        other = _compute_deadline(spec, options)
        if other["dies_ad_quem"] != result["dies_ad_quem"]:
            alternatives.append({"date": other["dies_ad_quem"], "dies_a_quo": other["dies_a_quo"], "reason": reason, "requires": requires})

    crossed = {day: name for day, name in notes["proof_dependent"].items()
               if date.fromisoformat(result["base_date"]) <= day <= date.fromisoformat(result["dies_ad_quem"])}
    if crossed:
        listed = ", ".join(f"{name} ({day.isoformat()})" for day, name in sorted(crossed.items()))
        result["warnings"].append(f"O prazo atravessa dia sem expediente em muitos tribunais, contado como útil por não ser feriado nacional: {listed}.")
        _alternative({"extra_holidays": crossed}, f"Sem expediente em: {listed}",
                     "Ato do tribunal de origem juntado na interposição (CPC, art. 1.003, § 6º, Lei 14.939/2024)")
    if notes["multiplier_alternative"]:
        factor, basis = notes["multiplier_alternative"]
        _alternative({"multiplier": factor}, f"Prazo em dobro. {basis}", "Precedente da Turma ou do tribunal competente")
    if notes["tacit_in_recess"]:
        _alternative({"tacit_after_recess": True}, "Intimação tácita que cai no recesso considerada feita no primeiro dia útil após 20/01",
                     "Precedente do tribunal: o decêndio da Lei 11.419/2006, art. 5º, § 3º, prorrogado pelo CPC, art. 220")
    if notes["public_tacit_on_closed_day"]:
        _alternative({"public_tacit_next_business_day": True}, "Citação tácita que termina em dia sem expediente considerada feita no primeiro dia útil seguinte",
                     "Precedente ou norma do tribunal: a Res. CNJ 185/2013, art. 21, II, prevê isso para o PJe; a Res. CNJ 455/2022, art. 20, § 3º-A, não repete a regra")
    if notes["fifth_day_counted"]:
        _alternative({"exclude_fifth_day": True}, "Quinto dia útil da citação eletrônica (CPC, art. 231, IX) como dia do começo, excluído pelo art. 224",
                     "Conferir o entendimento do juízo antes de usar o dia a mais")
    if notes["electoral_default"]:
        _alternative({"electoral_continuous": False}, "Feito eleitoral fora da LC 64/1990, com prorrogação de fim de semana e feriado",
                     "Confirmar que o rito e a resolução do TSE admitem a prorrogação")
    if notes["recess_optional"]:
        _alternative({"recesso_suspends": True}, "Suspensão de 20/12 a 20/01 (CPP, art. 798-A)",
                     "Não ser hipótese excluída: réu preso, Lei Maria da Penha ou medida urgente reconhecida pelo juízo")
    dates = [result["dies_ad_quem"], *[item["date"] for item in alternatives]]
    result["safe_deadline"] = min(dates)
    result["latest_arguable_deadline"] = max(dates)
    result["alternatives"] = sorted(alternatives, key=lambda item: item["date"])
    if alternatives:
        result["warnings"].append(f"Datas divergentes: protocolar até {result['safe_deadline']}. A data {result['latest_arguable_deadline']} "
                                  "depende do fundamento e da prova indicados em alternatives.")
    return result


def _compute_deadline(spec: dict, options: dict) -> dict:
    """Uma contagem completa. options troca um critério controvertido por vez (ver calculate_deadline)."""
    base_days = spec.get("days")
    if not isinstance(base_days, int) or isinstance(base_days, bool) or base_days < 1:
        raise ValueError("days deve ser inteiro positivo (>= 1)")

    base_date = iso_date(spec["base_date"], "base_date")
    rito = str(spec.get("rito", "civel")).lower().strip()
    if rito not in SUPPORTED_RITOS:
        raise ValueError(f"rito não suportado: {rito!r}. Opções: {sorted(SUPPORTED_RITOS)}")

    counting_mode = spec.get("counting_mode")
    if counting_mode is None:
        counting_mode = "business_days" if rito in BUSINESS_DAY_RITOS else "calendar_days"
    if counting_mode not in {"business_days", "calendar_days"}:
        raise ValueError("counting_mode deve ser 'business_days' ou 'calendar_days'")

    intimation_mode = str(spec.get("intimation_mode", "dje")).lower().strip()
    if intimation_mode not in SUPPORTED_INTIMATION_MODES:
        raise ValueError(f"intimation_mode inválido: {intimation_mode!r}. Opções: {sorted(SUPPORTED_INTIMATION_MODES)}")

    process_medium = str(spec.get("process_medium", "eletronico")).lower().strip()
    if process_medium not in {"eletronico", "fisico"}:
        raise ValueError("process_medium deve ser 'eletronico' ou 'fisico'")

    if spec.get("litisconsortes_dobra"):
        if process_medium == "eletronico":
            raise ValueError(
                "CPC, art. 229, § 2º: não se aplica a contagem em dobro para litisconsortes com diferentes "
                "procuradores quando o processo tramitar em autos eletrônicos."
            )

    warnings: list[str] = []
    multiplier, multiplier_alternative = _resolve_multiplier(spec, rito, warnings)
    multiplier = options.get("multiplier", multiplier)
    effective_days = base_days * multiplier

    electoral = spec.get("electoral_period")
    electoral_default = electoral is None and rito == "eleitoral" and _in_electoral_period(base_date)
    continuous = bool(options.get("electoral_continuous", electoral if electoral is not None else electoral_default)) and rito == "eleitoral"
    if continuous:
        warnings.append("Período eleitoral: prazo contínuo e peremptório, sem suspensão nem prorrogação em sábado, domingo e feriado "
                        "(LC 64/1990, art. 16).")
    court_cal = spec.get("court_calendar") or {}
    inc_justica = bool(spec.get("include_dia_da_justica", court_cal.get("include_dia_da_justica", False)))
    inc_quinta = bool(spec.get("include_quinta_feira_santa", court_cal.get("include_quinta_feira_santa", False)))
    inc_carnaval = bool(spec.get("include_carnaval", court_cal.get("include_carnaval", False)))
    inc_corpus = bool(spec.get("include_corpus_christi", court_cal.get("include_corpus_christi", False)))

    recesso_suspends = options.get("recesso_suspends", spec.get("recesso_suspends"))
    recess_optional = recesso_suspends is None and rito in {"penal", "execucao_penal"}
    if recesso_suspends is None:
        recesso_suspends = rito in BUSINESS_DAY_RITOS
        if recess_optional:
            warnings.append(
                "Rito penal: recesso_suspends=False por padrão (CPP, art. 798, caput — réu preso/urgentes); "
                "para hipóteses abrangidas pelo art. 798-A do CPP (Lei 14.365/2022), defina recesso_suspends=True."
            )

    local_holidays_map: dict[date, str] = dict(options.get("extra_holidays") or {})
    informed_local = False
    for item in spec.get("local_holidays") or []:
        informed_local = True
        if isinstance(item, str):
            local_holidays_map[date.fromisoformat(item)] = "Feriado local informado"
        elif isinstance(item, dict) and "date" in item:
            local_holidays_map[date.fromisoformat(str(item["date"]))] = str(item.get("name", "Feriado local informado"))
        else:
            raise ValueError("Item inválido em local_holidays")
    if informed_local or inc_corpus or inc_carnaval or inc_quinta:
        warnings.append(
            "Feriado local considerado: nos termos do art. 1.003, § 6º, do CPC (redação dada pela Lei 14.939/2024), "
            "comprovar o feriado local no ato da interposição, cabendo intimação para suprir eventual omissão antes de "
            "reconhecer intempestividade."
        )

    suspensions_list: list[tuple[date, date, str]] = []
    for item in spec.get("suspensions") or []:
        s_start = date.fromisoformat(str(item["start"]))
        s_end = date.fromisoformat(str(item["end"]))
        if s_start > s_end:
            raise ValueError("Período de suspensão invertido")
        suspensions_list.append((s_start, s_end, str(item.get("reason", "Suspensão processual informada"))))

    outage_dates = {date.fromisoformat(str(d)) for d in (spec.get("system_outage_on_start_or_end") or [])}

    holiday_cache: dict[int, dict[date, str]] = {}

    def _holidays_for_year(yr: int) -> dict[date, str]:
        if yr not in holiday_cache:
            holiday_cache[yr] = national_holidays(
                yr,
                include_dia_da_justica=inc_justica,
                include_quinta_feira_santa=inc_quinta,
                include_carnaval=inc_carnaval,
                include_corpus_christi=inc_corpus,
            )
        return holiday_cache[yr]

    def _day_non_working_reason(day: date, *, check_recesso_suspension: bool = True) -> str | None:
        if continuous:
            return None
        if day.weekday() >= 5:
            return f"Fim de semana ({WEEKDAY_NAMES_PT[day.weekday()]})"
        nat = _holidays_for_year(day.year).get(day)
        if nat:
            return f"Feriado nacional: {nat}"
        loc = local_holidays_map.get(day)
        if loc:
            return f"Feriado local: {loc}"
        for s_start, s_end, s_reason in suspensions_list:
            if s_start <= day <= s_end:
                return f"Suspensão: {s_reason}"
        if check_recesso_suspension and recesso_suspends and _is_recesso_date(day):
            return "Suspensão de prazos / recesso forense (20/12 a 20/01 — CPC, art. 220 / CLT, art. 775-A)"
        return None

    def _is_publication_day(day: date) -> bool:
        """Dia em que a publicação ou intimação produz efeito. O recesso suspende o prazo, não a publicação
        (CPC, arts. 212, 216 e 220; STJ, AgInt no AREsp 2.498.962/BA e EDcl nos EDcl no AgInt no AREsp 1.754.744)."""
        if not recesso_suspends:
            return _is_expediente_day(day)
        return _day_non_working_reason(day, check_recesso_suspension=False) is None

    def _publication_same_or_next(day: date) -> date:
        while not _is_publication_day(day):
            day += timedelta(days=1)
        return day

    def _is_expediente_day(day: date) -> bool:
        """Dia útil forense para início e prorrogação de termo final."""
        if continuous:
            return True
        if _day_non_working_reason(day, check_recesso_suspension=True) is not None:
            return False
        if not recesso_suspends and _is_forensic_recess_expediente_closed(day) and rito != "material_decadencial":
            return False
        return True

    def _next_business_day_after(day: date, *, check_outage: bool = False) -> date:
        cur = day + timedelta(days=1)
        while not _is_expediente_day(cur) or (check_outage and cur in outage_dates):
            cur += timedelta(days=1)
        return cur

    def _same_or_next_business_day(day: date, *, check_outage: bool = False) -> date:
        cur = day
        while not _is_expediente_day(cur) or (check_outage and cur in outage_dates):
            cur += timedelta(days=1)
        return cur

    publication_or_intimation: date | None = None
    dies_a_quo: date | None = None
    outage_applied = False
    tacit_in_recess = False
    fifth_day_counted = False
    public_tacit_on_closed_day = False

    def _start_after_confirmation(confirmed: date, start_rule: str) -> date:
        # CPC, art. 231, IX; Res. CNJ 455/2022, art. 20, § 3º-B: quinto dia útil, para particulares e para a Fazenda.
        if start_rule == "next_business_day":
            return _next_business_day_after(confirmed, check_outage=False)
        if start_rule != "fifth_business_day_art231_ix":
            raise ValueError("djen_confirmed_start_rule deve ser 'fifth_business_day_art231_ix' ou 'next_business_day'")
        current = confirmed
        for _ in range(6 if options.get("exclude_fifth_day") else 5):
            current = _next_business_day_after(current, check_outage=False)
        return current

    if intimation_mode == "dje":
        # Lei 11.419/2006, art. 4º, §§ 3º e 4º: disponibilização -> publicação no 1º dia útil seguinte -> início no 1º dia útil seguinte.
        publication_or_intimation = _publication_same_or_next(base_date + timedelta(days=1))
        raw_start = _next_business_day_after(publication_or_intimation, check_outage=False)
        dies_a_quo = _same_or_next_business_day(raw_start, check_outage=True)
        if dies_a_quo != raw_start:
            outage_applied = True

    elif intimation_mode == "portal_eletronico":
        # Lei 11.419/2006, art. 5º, §§ 1º a 3º: até 10 dias corridos da remessa, prorrogando se cair em dia não útil.
        tacit_raw = base_date + timedelta(days=10)
        tacit_date = _publication_same_or_next(tacit_raw)
        if recesso_suspends and _is_recesso_date(tacit_date):
            tacit_in_recess = not spec.get("consultation_date")
            if options.get("tacit_after_recess"):
                tacit_date = _same_or_next_business_day(tacit_raw, check_outage=False)
        warnings.append("Portal eletrônico: se a lei não exige intimação pessoal, o prazo conta da publicação no DJEN, e não da consulta "
                        "nem dos 10 dias (Res. CNJ 455/2022, art. 11, § 3º, com a Res. 569/2024). Conferir se houve publicação anterior.")
        consult_raw = spec.get("consultation_date")
        if consult_raw:
            consult_d = date.fromisoformat(str(consult_raw))
            if consult_d < base_date:
                raise ValueError("consultation_date anterior à base_date")
            if consult_d <= tacit_date:
                publication_or_intimation = _publication_same_or_next(consult_d)
            else:
                publication_or_intimation = tacit_date
                warnings.append("Consulta posterior ao decêndio legal: considerada intimação tácita ao fim dos 10 dias corridos (Lei 11.419/2006, art. 5º, § 3º).")
        else:
            publication_or_intimation = tacit_date
        raw_start = _next_business_day_after(publication_or_intimation, check_outage=False)
        dies_a_quo = _same_or_next_business_day(raw_start, check_outage=True)
        if dies_a_quo != raw_start:
            outage_applied = True

    elif intimation_mode == "djen_citacao":
        # Res. CNJ 455/2022 (alt. Res. CNJ 569/2024) + CPC, arts. 231, IX e 246, §§ 1º-A a 1º-C.
        recipient_kind = str(spec.get("recipient_kind", "pj_privada")).lower().strip()
        confirm_raw = spec.get("confirmation_date") or spec.get("consultation_date")
        if recipient_kind in {"fazenda_publica", "direito_publico"}:
            tacit_window_end = base_date + timedelta(days=10)
            conf_d = date.fromisoformat(str(confirm_raw)) if confirm_raw else None
            if conf_d is not None and conf_d < base_date:
                raise ValueError("confirmation_date anterior à base_date")
            if conf_d is not None and conf_d <= tacit_window_end:
                publication_or_intimation = _same_or_next_business_day(conf_d, check_outage=False)
                start_rule = spec.get("djen_confirmed_start_rule", "fifth_business_day_art231_ix")
                raw_start = _start_after_confirmation(publication_or_intimation, start_rule)
                fifth_day_counted = start_rule == "fifth_business_day_art231_ix"
            else:
                # Res. CNJ 455/2022, art. 20, § 3º-A: citada "na data do término" dos 10 dias corridos.
                publication_or_intimation = tacit_window_end
                public_tacit_on_closed_day = not _is_expediente_day(tacit_window_end)
                if options.get("public_tacit_next_business_day"):
                    publication_or_intimation = _same_or_next_business_day(tacit_window_end, check_outage=False)
                raw_start = _next_business_day_after(publication_or_intimation, check_outage=False)
            dies_a_quo = _same_or_next_business_day(raw_start, check_outage=True)
            if dies_a_quo != raw_start:
                outage_applied = True
        elif recipient_kind == "pj_privada":
            # Janela de 3 dias úteis para confirmação expressa (CPC, art. 246, § 1º-A).
            conf_limit = base_date
            for _ in range(3):
                conf_limit = _next_business_day_after(conf_limit, check_outage=False)
            if confirm_raw:
                conf_d = date.fromisoformat(str(confirm_raw))
                if conf_d < base_date:
                    raise ValueError("confirmation_date anterior à base_date")
                if conf_d <= conf_limit:
                    publication_or_intimation = _same_or_next_business_day(conf_d, check_outage=False)
                    start_rule = spec.get("djen_confirmed_start_rule", "fifth_business_day_art231_ix")
                    raw_start = _start_after_confirmation(publication_or_intimation, start_rule)
                    fifth_day_counted = start_rule == "fifth_business_day_art231_ix"
                    dies_a_quo = _same_or_next_business_day(raw_start, check_outage=True)
                    if dies_a_quo != raw_start:
                        outage_applied = True
            if dies_a_quo is None:
                warnings.append(
                    f"Citação eletrônica (Domicílio Judicial Eletrônico) de PJ privada não confirmada em até 3 dias úteis "
                    f"(limite {conf_limit.isoformat()}): não há citação tácita para PJ privada (CPC, art. 246, § 1º-A e Res. CNJ 455/2022 / 569/2024); "
                    "necessária renovação da citação pelos meios ordinários e apresentação de justa causa na primeira oportunidade sob pena de multa de até 5% (art. 246, § 1º-C, CPC)."
                )
                return {
                    "base_date": base_date.isoformat(),
                    "rito": rito,
                    "counting_mode": counting_mode,
                    "intimation_mode": intimation_mode,
                    "recipient_kind": recipient_kind,
                    "process_medium": process_medium,
                    "base_days": base_days,
                    "multiplier": multiplier,
                    "effective_days": effective_days,
                    "confirmation_deadline": conf_limit.isoformat(),
                    "citation_confirmed": False,
                    "publication_or_effective_intimation_date": None,
                    "dies_a_quo": None,
                    "dies_ad_quem": None,
                    "audit_trail": [],
                    "warnings": warnings,
                    "legal_status": "awaiting_valid_citation_no_tacit_citation_pj_privada",
                }
        else:
            raise ValueError("recipient_kind em djen_citacao deve ser 'pj_privada' ou 'fazenda_publica'")

    else:  # in_person_or_hearing / juntada
        if rito == "material_decadencial" and not spec.get("prorrogate_start", False):
            publication_or_intimation = base_date
            dies_a_quo = base_date + timedelta(days=1)
        else:
            publication_or_intimation = _publication_same_or_next(base_date)
            raw_start = _next_business_day_after(publication_or_intimation, check_outage=False)
            dies_a_quo = _same_or_next_business_day(raw_start, check_outage=True)
            if dies_a_quo != raw_start:
                outage_applied = True

    assert dies_a_quo is not None
    counted = 0
    cur = dies_a_quo
    counting_days_map: dict[date, tuple[bool, int | None, str]] = {}

    if counting_mode == "business_days":
        while True:
            reason_non = _day_non_working_reason(cur, check_recesso_suspension=True)
            if reason_non is None:
                counted += 1
                if counted == effective_days and cur in outage_dates:
                    # O último dia útil teve indisponibilidade do sistema: conta o prazo, mas prorroga o vencimento.
                    counting_days_map[cur] = (True, counted, f"Dia útil #{counted} (indisponibilidade do sistema no termo final — prorroga)")
                    outage_applied = True
                    cur += timedelta(days=1)
                    while not _is_expediente_day(cur) or cur in outage_dates:
                        if cur in outage_dates:
                            outage_applied = True
                        r_pr = _day_non_working_reason(cur, check_recesso_suspension=True) or "Indisponibilidade do sistema eletrônico (Lei 11.419/2006, art. 10, § 2º)"
                        counting_days_map[cur] = (False, None, f"Prorrogação do vencimento: {r_pr}")
                        cur += timedelta(days=1)
                    dies_ad_quem = cur
                    counting_days_map[cur] = (False, effective_days, "Termo final prorrogado (Lei 11.419/2006, art. 10, § 2º)")
                    break
                counting_days_map[cur] = (True, counted, f"Dia útil #{counted}")
                if counted == effective_days:
                    dies_ad_quem = cur
                    break
            else:
                counting_days_map[cur] = (False, None, reason_non)
            cur += timedelta(days=1)
    else:
        # Prazo em dias corridos (CPP art. 798, Lei 11.101 art. 189 § 1º I, Eleitoral, Decadencial).
        while True:
            susp_reason = None
            for s_start, s_end, s_r in suspensions_list:
                if s_start <= cur <= s_end:
                    susp_reason = f"Suspensão: {s_r}"
                    break
            if susp_reason is None and recesso_suspends and _is_recesso_date(cur):
                susp_reason = "Suspensão de prazos no recesso forense (configuração explícita / CPP art. 798-A)"
            if susp_reason is not None:
                counting_days_map[cur] = (False, None, susp_reason)
            else:
                counted += 1
                counting_days_map[cur] = (True, counted, f"Dia corrido #{counted}")
                if counted == effective_days:
                    if not _is_expediente_day(cur) or cur in outage_dates:
                        if cur in outage_dates:
                            outage_applied = True
                        cur += timedelta(days=1)
                        while not _is_expediente_day(cur) or cur in outage_dates:
                            if cur in outage_dates:
                                outage_applied = True
                            r_pr = _day_non_working_reason(cur, check_recesso_suspension=recesso_suspends) or "Sem expediente forense / indisponibilidade do sistema"
                            counting_days_map[cur] = (False, None, f"Prorrogação do termo final: {r_pr}")
                            cur += timedelta(days=1)
                        dies_ad_quem = cur
                        counting_days_map[cur] = (False, effective_days, "Termo final prorrogado para o 1º dia útil seguinte (CPP art. 798 § 3º / CC art. 132 § 1º)")
                    else:
                        dies_ad_quem = cur
                    break
            cur += timedelta(days=1)

    if outage_applied:
        warnings.append(
            "Prorrogação por indisponibilidade do sistema eletrônico aplicada (Lei 11.419/2006, art. 10, § 2º e Res. CNJ 185/2013): "
            "juntar certidão oficial de indisponibilidade do tribunal no ato do protocolo; eventual ausência da certidão "
            "enseja intimação prévia para regularização nos termos do art. 1.003, § 6º, do CPC (Lei 14.939/2024)."
        )

    audit_trail: list[dict] = []
    step = base_date
    while step <= dies_ad_quem:
        is_bus = _is_expediente_day(step) and step not in outage_dates
        if step < dies_a_quo:
            if step == base_date and step == publication_or_intimation:
                reason = "Data-base / intimação efetiva (exclui-se o dia do começo — CPC, art. 224)"
            elif step == base_date:
                reason = f"Data-base ({intimation_mode})"
            elif step == publication_or_intimation:
                reason = "Data considerada como publicação / intimação efetiva"
            elif step in outage_dates:
                reason = "Indisponibilidade do sistema eletrônico no início do prazo (Lei 11.419/2006, art. 10, § 2º)"
            else:
                reason = _day_non_working_reason(step, check_recesso_suspension=True) or "Aguardando aperfeiçoamento da intimação / início do prazo"
            audit_trail.append({
                "date": step.isoformat(),
                "weekday": WEEKDAY_NAMES_PT[step.weekday()],
                "is_business_day": is_bus,
                "counted": False,
                "day_count": None,
                "reason": reason,
            })
        else:
            was_counted, d_num, d_reason = counting_days_map[step]
            audit_trail.append({
                "date": step.isoformat(),
                "weekday": WEEKDAY_NAMES_PT[step.weekday()],
                "is_business_day": is_bus,
                "counted": was_counted,
                "day_count": d_num,
                "reason": d_reason,
            })
        step += timedelta(days=1)

    return {
        "base_date": base_date.isoformat(),
        "rito": rito,
        "counting_mode": counting_mode,
        "intimation_mode": intimation_mode,
        "process_medium": process_medium,
        "base_days": base_days,
        "multiplier": multiplier,
        "effective_days": effective_days,
        "publication_or_effective_intimation_date": publication_or_intimation.isoformat() if publication_or_intimation else None,
        "dies_a_quo": dies_a_quo.isoformat(),
        "dies_ad_quem": dies_ad_quem.isoformat(),
        "audit_trail": audit_trail,
        "warnings": warnings,
        "legal_status": "deterministic_deadline_calculation_verify_local_court_calendar",
        "_notes": {
            "proof_dependent": {} if continuous else {
                day: name for year in range(base_date.year, dies_ad_quem.year + 1) for day, name in proof_dependent_days(year).items()
                if day.weekday() < 5 and _day_non_working_reason(day) is None
            },
            "multiplier_alternative": multiplier_alternative,
            "tacit_in_recess": tacit_in_recess,
            "fifth_day_counted": fifth_day_counted,
            "public_tacit_on_closed_day": public_tacit_on_closed_day,
            "electoral_default": electoral_default,
            "recess_optional": recess_optional and any(
                _is_recesso_date(dies_a_quo + timedelta(days=offset)) for offset in range((dies_ad_quem - dies_a_quo).days + 1)),
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Calculadora determinística de prazos processuais brasileiros")
    parser.add_argument("--input", type=Path, help="Arquivo JSON de especificação para calculate_deadline")
    parser.add_argument("--holidays-year", type=int, help="Lista os feriados nacionais calculados para o ano informado")
    args = parser.parse_args(argv)
    try:
        if args.holidays_year is not None:
            hols = {k.isoformat(): v for k, v in national_holidays(args.holidays_year).items()}
            print(json.dumps({"year": args.holidays_year, "easter_sunday": easter_sunday(args.holidays_year).isoformat(),
                              "holidays": hols}, ensure_ascii=False, indent=2))
            return 0
        if args.input:
            spec = json.loads(args.input.read_text(encoding="utf-8"))
        elif not sys.stdin.isatty():
            spec = json.loads(sys.stdin.read())
        else:
            parser.error("Informe --input ARQUIVO.json ou --holidays-year ANO")
            return 2
        result = calculate_deadline(spec)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
