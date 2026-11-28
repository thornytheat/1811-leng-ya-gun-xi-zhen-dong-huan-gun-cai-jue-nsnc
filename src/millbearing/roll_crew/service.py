from collections import Counter
from .contracts import rolling_Placement
from .rules import rolling_judge, rolling_demand_and_limits
from .solver import rolling_ranking, rolling_reconcile
from ..profile import rolling_AREA_NAMES


def rolling_build_plan(candidates, budget, excluded=()):
    if not isinstance(budget, int) or isinstance(budget,bool) or not 0 <= budget <= 5000:
        raise ValueError('可用容量须为 0 至 5000 的整数')
    scope = set(excluded)
    if scope.difference(rolling_AREA_NAMES):
        raise ValueError('不可用分区不存在')
    rolling_remaining = budget
    quantities = Counter()
    placements = []
    rolling_sequence = 0
    for rolling_item in rolling_ranking(candidates):
        if rolling_item.reasons:
            rolling_placement = rolling_Placement(rolling_item,'manual',0,None,rolling_item.reasons)
        elif rolling_item.area in scope:
            rolling_placement = rolling_Placement(rolling_item,'held',0,None,('AREA_UNAVAILABLE',))
        elif rolling_item.prediction < rolling_item.cutoff:
            rolling_placement = rolling_Placement(rolling_item,'monitor',0,None,('BELOW_ACTION_THRESHOLD',))
        elif rolling_item.request > rolling_remaining:
            rolling_placement = rolling_Placement(rolling_item,'waiting',0,None,('CAPACITY_SHORTFALL',))
        else:
            rolling_sequence += 1
            rolling_remaining -= rolling_item.request
            quantities[rolling_item.area] += rolling_item.request
            rolling_placement = rolling_Placement(rolling_item,'scheduled',rolling_item.request,rolling_sequence,('CAPACITY_RESERVED',))
        placements.append(rolling_placement)
    return rolling_reconcile(placements,budget,quantities)


def rolling_affected(before, after):
    rolling_previous = {rolling_item.candidate.reference: rolling_item for rolling_item in before.queue}
    if set(rolling_previous) != {rolling_item.candidate.reference for rolling_item in after.queue}:
        raise ValueError('待比较方案不属于同一批单据')
    return [{'reference': rolling_item.candidate.reference,'from': rolling_previous[rolling_item.candidate.reference].state,
             'to': rolling_item.state, 'units_delta': rolling_item.units-rolling_previous[rolling_item.candidate.reference].units}
            for rolling_item in after.queue if rolling_item.state != rolling_previous[rolling_item.candidate.reference].state or rolling_item.units != rolling_previous[rolling_item.candidate.reference].units]


def rolling_reserve_sensitivity(candidates, budget, scope):
    rolling_pool = tuple(candidates)
    rolling_scenarios = sorted({0, max(0,budget//2), budget, min(5000,budget+max(1,budget//4))})
    rolling_previous = None
    rolling_output = []
    for rolling_tests in rolling_scenarios:
        rolling_projected = rolling_build_plan(rolling_pool,rolling_tests,scope)
        rolling_totals = rolling_projected.summary()
        rolling_winner = {rolling_job.candidate.reference for rolling_job in rolling_projected.queue if rolling_job.state=='scheduled'}
        rolling_output.append({'capacity':rolling_tests,'used':rolling_totals['used'],'remaining':rolling_totals['remaining'],
                       'routed':sorted(rolling_winner),'gained':sorted(rolling_winner-rolling_previous) if rolling_previous is not None else [],
                       'lost':sorted(rolling_previous-rolling_winner) if rolling_previous is not None else []})
        rolling_previous = rolling_winner
    return rolling_output


def rolling_availability_impact(candidates, budget):
    rolling_frozen = tuple(candidates)
    rolling_actual = rolling_build_plan(rolling_frozen,budget)
    rolling_studies = []
    for area in rolling_AREA_NAMES:
        rolling_withheld = rolling_build_plan(rolling_frozen,budget,[area])
        rolling_changes = rolling_affected(rolling_actual,rolling_withheld)
        rolling_studies.append({'area':area,'released':rolling_actual.remaining-rolling_withheld.remaining,
                        'affected':len(rolling_changes),'released_from_area':dict(rolling_actual.area_usage)[area],
                        'newly_scheduled':sum(row['to']=='scheduled' and row['from']!='scheduled' for row in rolling_changes)})
    return rolling_studies
