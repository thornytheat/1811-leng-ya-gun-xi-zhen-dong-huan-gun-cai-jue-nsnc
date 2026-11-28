from dataclasses import dataclass
from datetime import datetime
from ..roll_signal.contracts import rolling_Record

@dataclass(frozen=True, slots=True)
class rolling_Window:
    position: str
    dates: tuple[datetime, datetime]
    booked: tuple[rolling_Record, ...]
    excluded: tuple[tuple[str, str], ...]

    def count(self):
        return len(self.booked)

    def row_keys(self):
        return {rolling_item.reference for rolling_item in self.booked}

    def report(self):
        return {'name': self.position, 'from': self.dates[0].isoformat(),
                'through': self.dates[1].isoformat(), 'eligible': len(self.booked),
                'excluded': [{'reference': code, 'reason': rolling_reason} for code, rolling_reason in self.excluded]}

@dataclass(frozen=True, slots=True)
class rolling_Clock:
    opened: datetime
    fit_end: datetime
    calibration_end: datetime
    scored: datetime
    embargo_hours: int

    def __post_init__(self):
        if any(t.utcoffset() is None for t in (self.opened, self.fit_end, self.calibration_end, self.scored)):
            raise ValueError('回放时间须带时区')
        if not self.opened < self.fit_end < self.calibration_end < self.scored:
            raise ValueError('回放时间必须递增')
        if not 0 <= self.embargo_hours <= 48:
            raise ValueError('隔离期间超限')

@dataclass(frozen=True, slots=True)
class rolling_Replay:
    fit: rolling_Window
    calibration: rolling_Window
    audit: rolling_Window
    live: tuple[rolling_Record, ...]
    carried: tuple[str, ...]

    def sections(self):
        return [self.fit.report(), self.calibration.report(), self.audit.report()]
