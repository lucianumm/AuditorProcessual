"""Recusa de campo desconhecido e de campo ausente nas especificações dos motores de cálculo.

Campo com nome errado não pode ser ignorado: o resultado sairia com a regra padrão, sem aviso.
Chaves que começam com "_" são comentários do usuário e passam.
"""
from __future__ import annotations

import difflib
from datetime import date
from typing import Any, Iterable


def reject_unknown(spec: Any, allowed: Iterable[str], where: str) -> dict:
    if not isinstance(spec, dict):
        raise ValueError(f"{where}: esperado um objeto JSON com campos nomeados")
    names = set(allowed)
    problems = []
    for key in spec:
        if key in names or str(key).startswith("_"):
            continue
        close = difflib.get_close_matches(str(key), sorted(names), n=1, cutoff=0.6)
        problems.append(f"'{key}'" + (f" (seria '{close[0]}'?)" if close else ""))
    if problems:
        raise ValueError(f"{where}: campo desconhecido {', '.join(problems)}. Campos aceitos: {', '.join(sorted(names))}")
    return spec


def reject_unknown_items(items: Any, allowed: Iterable[str], where: str) -> None:
    for index, item in enumerate(items or [], start=1):
        if isinstance(item, dict):
            reject_unknown(item, allowed, f"{where}[{index}]")


def require(spec: dict, names: Iterable[str], where: str) -> None:
    missing = [name for name in names if spec.get(name) is None]
    if missing:
        raise ValueError(f"{where}: campo obrigatório ausente: {', '.join(missing)}")


def iso_date(value: Any, field: str) -> date:
    try:
        return date.fromisoformat(str(value))
    except ValueError as error:
        raise ValueError(f"{field}: data inválida {value!r}; usar AAAA-MM-DD") from error
