from __future__ import annotations


class PortfolioConstraints:
    def __init__(self, *, max_position_weight: float = 1.0):
        self.max_position_weight = float(max_position_weight)
        if self.max_position_weight <= 0:
            raise ValueError("max_position_weight must be > 0")

    def apply(self, target_weights: dict[str, float]) -> dict[str, float]:
        if not target_weights:
            return {}
        clipped: dict[str, float] = {}
        for code, weight in target_weights.items():
            w = float(max(0.0, weight))
            if w <= 0:
                continue
            clipped[code] = min(w, self.max_position_weight)
        total = float(sum(clipped.values()))
        if total <= 0:
            return {}
        return {code: w / total for code, w in clipped.items()}
