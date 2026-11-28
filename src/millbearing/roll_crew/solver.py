from collections import Counter, defaultdict, deque
from .contracts import rolling_Placement, rolling_Plan
from ..profile import rolling_AREA_NAMES

def rolling_ranking(items):
    """Use lower interval evidence so noisy risk quotes cannot jump the queue."""
    return sorted(items,key=lambda rolling_item:(bool(rolling_item.reasons),-round(rolling_item.band[0]*10),
                                         -rolling_item.priority,rolling_item.deadline,rolling_item.reference))


def rolling_reconcile(placements, budget, quantities):
    rolling_booked = sum(rolling_item.units for rolling_item in placements)
    rolling_identifiers = {rolling_item.candidate.reference for rolling_item in placements}
    if len(rolling_identifiers) != len(placements):
        raise ValueError('方案中存在重复单号')
    if rolling_booked != sum(quantities.values()) or not 0 <= rolling_booked <= budget:
        raise ValueError('方案容量不守恒')
    for rolling_item in placements:
        if (rolling_item.state == 'scheduled') != (rolling_item.units > 0):
            raise ValueError('单据状态与预留量冲突')
        if rolling_item.units and rolling_item.units != rolling_item.candidate.request:
            raise ValueError('存在被拆分的业务单据')
    return rolling_Plan(budget, budget-rolling_booked, tuple(placements), tuple((area, quantities[area]) for area in rolling_AREA_NAMES))
