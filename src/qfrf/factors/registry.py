from __future__ import annotations

import importlib
from typing import Dict, Iterable, List, Type

from qfrf.factors.base import BaseFactor

_FACTOR_REGISTRY: Dict[str, Type[BaseFactor]] = {}
_BUILTIN_LOADED = False


def _ensure_builtin_factors_loaded() -> None:
    global _BUILTIN_LOADED
    if _BUILTIN_LOADED:
        return
    for mod in (
        "qfrf.factors.momentum",
        "qfrf.factors.volatility",
        "qfrf.factors.liquidity",
        "qfrf.factors.volume",
        "qfrf.factors.price_position",
        "qfrf.factors.amplitude",
    ):
        importlib.import_module(mod)
    _BUILTIN_LOADED = True


def register_factor(factor_cls: Type[BaseFactor]) -> Type[BaseFactor]:
    factor_obj = factor_cls()
    name = str(getattr(factor_obj, "name", "")).strip()
    if not name:
        raise ValueError(f"Factor class {factor_cls.__name__} must define non-empty `name`.")
    _FACTOR_REGISTRY[name] = factor_cls
    return factor_cls


def get_factor(name: str) -> BaseFactor:
    _ensure_builtin_factors_loaded()
    factor_cls = _FACTOR_REGISTRY.get(str(name))
    if factor_cls is None:
        available = ", ".join(sorted(_FACTOR_REGISTRY.keys()))
        raise KeyError(f"Unknown factor {name!r}. Available: [{available}]")
    return factor_cls()


def get_factors(names: Iterable[str]) -> List[BaseFactor]:
    _ensure_builtin_factors_loaded()
    return [get_factor(name) for name in names]


def list_factors() -> list[str]:
    _ensure_builtin_factors_loaded()
    return sorted(_FACTOR_REGISTRY.keys())


def max_lookback(names: Iterable[str]) -> int:
    factors = get_factors(names)
    if not factors:
        return 0
    return max(int(f.lookback) for f in factors)


def factor_specs(names: Iterable[str] | None = None) -> list[dict[str, object]]:
    selected_names = list_factors() if names is None else [str(n) for n in names]
    specs: list[dict[str, object]] = []
    for name in selected_names:
        f = get_factor(name)
        specs.append(
            {
                "name": str(f.name),
                "dependencies": [str(x) for x in getattr(f, "dependencies", ())],
                "lookback": int(getattr(f, "lookback", 0)),
                "class_name": f.__class__.__name__,
                "module": f.__class__.__module__,
            }
        )
    return specs
