from dataclasses import dataclass
from ..profile import rolling_FIELDS

rolling_FIELD_KEYS = tuple(field[0] for field in rolling_FIELDS)
# 录入端物理量上限（与解析器放行范围一致），误差范围不得把读数推出该边界。
rolling_FIELD_LIMITS = (224.0, 184.0, 384.0, 400.0)


@dataclass(frozen=True, slots=True)
class rolling_UncertaintyProfile:
    """工作台录入的四项读数误差范围（物理量 ± 半宽，同一班次内对所有单据生效）。"""
    margins: tuple[float, float, float, float]

    def __post_init__(self):
        if len(self.margins) != 4:
            raise ValueError('误差范围必须覆盖四项读数')
        normalized = []
        for key, margin, ceiling in zip(rolling_FIELD_KEYS, self.margins, rolling_FIELD_LIMITS, strict=True):
            if isinstance(margin, bool) or not isinstance(margin, (int, float)):
                raise ValueError(f'{key} 误差范围必须是数值')
            value = float(margin)
            if not 0.0 <= value <= ceiling:
                raise ValueError(f'{key} 误差范围须为 0 至 {ceiling:g} 的非负数')
            normalized.append(value)
        object.__setattr__(self, 'margins', tuple(normalized))

    @property
    def active(self):
        return any(margin > 0.0 for margin in self.margins)

    def key(self):
        return tuple(round(margin, 6) for margin in self.margins)

    def public(self):
        return {field: round(margin, 6) for field, margin in zip(rolling_FIELD_KEYS, self.margins, strict=True)}


rolling_ZERO_UNCERTAINTY = rolling_UncertaintyProfile((0.0, 0.0, 0.0, 0.0))


@dataclass(frozen=True, slots=True)
class rolling_CornerAudit:
    """一张单据在 2^4 个同时偏移角点上的试算结果。"""
    reference: str
    profile: rolling_UncertaintyProfile
    corners: tuple[dict, ...]
    supported: tuple[int, ...]
    robust_risk: float
    reasons: tuple[str, ...]

    @property
    def supported_count(self):
        return len(self.supported)

    @property
    def corner_count(self):
        return len(self.corners)

    def public(self):
        return {'reference': self.reference, 'margins': self.profile.public(),
                'corner_count': self.corner_count, 'supported_count': self.supported_count,
                'robust_risk': round(self.robust_risk, 6), 'reasons': self.reasons,
                'corners': self.corners}
