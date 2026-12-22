"""Data em que a lei aplicada por cada motor de cálculo foi lida no texto oficial.

O registro fica em references/engine_norms.json: dispositivo, regra aplicada, expressões que sustentam a
regra e hash do artigo lido. A comparação semanal com o texto oficial é feita no repositório por
scripts/engine_norms_watch.py; aqui só se informa, em cada resultado, até quando a lei foi conferida.
"""
from __future__ import annotations

import functools
import json
from pathlib import Path
from typing import Any, Callable

NORMS_PATH = Path(__file__).resolve().parents[1] / "references" / "engine_norms.json"


@functools.lru_cache(maxsize=1)
def _norms() -> tuple[dict[str, Any], ...]:
    return tuple(json.loads(NORMS_PATH.read_text(encoding="utf-8"))["norms"])


def checked_on(engine: str) -> str:
    """A leitura mais antiga entre os dispositivos do motor: o resultado vale até essa data, não até a mais nova."""
    dates = [norm["read_on"] for norm in _norms() if norm["engine"] == engine]
    if not dates:
        raise ValueError(f"Motor sem dispositivos registrados em engine_norms.json: {engine}")
    return min(dates)


def dated(engine: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Acrescenta `norma_conferida_em` ao resultado: lei publicada depois dessa data não foi considerada."""
    def wrap(function: Callable[..., Any]) -> Callable[..., Any]:
        @functools.wraps(function)
        def inner(*args: Any, **kwargs: Any) -> Any:
            result = function(*args, **kwargs)
            if isinstance(result, dict):
                result.setdefault("norma_conferida_em", checked_on(engine))
            return result
        return inner
    return wrap
