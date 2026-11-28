from dataclasses import dataclass, replace

@dataclass(frozen=True, slots=True)
class rolling_Candidate:
    reference: str
    area: str
    prediction: float
    band: tuple[float,float]
    request: int
    priority: float
    reasons: tuple[str,...]
    cutoff: float
    signals: tuple[dict,...]
    deadline: int
    source_revision: int
    # 误差角点试算给出的稳健风险（支持域内角点的最低超限概率）；缺省回落到区间下界。
    risk_value: float | None = None
    uncertainty: dict | None = None

    @property
    def robust_risk(self):
        return self.band[0] if self.risk_value is None else self.risk_value

    def public(self):
        return {'reference': self.reference, 'area': self.area, 'prediction': self.prediction,
                'band': self.band, 'request': self.request, 'priority': self.priority, 'reasons': self.reasons,
                'cutoff': self.cutoff, 'signals': self.signals, 'deadline': self.deadline,
                'source_revision': self.source_revision, 'robust_risk': round(self.robust_risk, 6),
                'uncertainty': self.uncertainty}

@dataclass(frozen=True, slots=True)
class rolling_Placement:
    candidate: rolling_Candidate
    state: str
    units: int
    position: int | None
    resolution: tuple[str,...]

    def public(self):
        return {**self.candidate.public(), 'state': self.state, 'units': self.units,
                'position': self.position, 'resolution': self.resolution}

@dataclass(frozen=True, slots=True)
class rolling_Plan:
    budget: int
    remaining: int
    queue: tuple[rolling_Placement,...]
    area_usage: tuple[tuple[str,int],...]
    objective: float = 0.0

    def summary(self):
        rolling_totals = {}
        for rolling_item in self.queue:
            rolling_totals[rolling_item.state] = rolling_totals.get(rolling_item.state, 0) + 1
        return {'capacity': self.budget, 'used': self.budget-self.remaining, 'remaining': self.remaining,
                'states': rolling_totals, 'by_area': dict(self.area_usage), 'total': len(self.queue),
                'objective': round(self.objective, 6)}
