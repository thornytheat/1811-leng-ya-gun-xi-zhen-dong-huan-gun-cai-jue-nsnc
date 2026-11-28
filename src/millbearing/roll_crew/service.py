from collections import Counter
from .contracts import rolling_Placement
from .rules import rolling_judge, rolling_demand_and_limits
from .solver import rolling_ranking, rolling_reconcile, rolling_choose_schedule, rolling_edd_feasible
from ..profile import rolling_AREA_NAMES


def rolling_build_plan(candidates, budget, excluded=()):
    if not isinstance(budget, int) or isinstance(budget,bool) or not 0 <= budget <= 5000:
        raise ValueError('可用容量须为 0 至 5000 的整数')
    scope = set(excluded)
    if scope.difference(rolling_AREA_NAMES):
        raise ValueError('不可用分区不存在')

    candidates = tuple(candidates)
    ranked = rolling_ranking(candidates)
    placements = {}
    quantities = Counter()

    # 规则顺序固定：硬复核 → 分区暂停 → 低于处置阈值 → 容量/窗口优化。
    for rolling_item in ranked:
        if rolling_item.reasons:
            placements[rolling_item.reference] = rolling_Placement(
                rolling_item, 'manual', 0, None, rolling_item.reasons)
        elif rolling_item.area in scope:
            placements[rolling_item.reference] = rolling_Placement(
                rolling_item, 'held', 0, None, ('AREA_UNAVAILABLE',))
        elif rolling_item.prediction < rolling_item.cutoff:
            placements[rolling_item.reference] = rolling_Placement(
                rolling_item, 'monitor', 0, None, ('BELOW_ACTION_THRESHOLD',))

    actionable = [rolling_item for rolling_item in ranked
                  if rolling_item.reference not in placements]
    selected, objective = rolling_choose_schedule(actionable, budget)

    # 逐个核对落选项：把该单先放入排程，再在剩余容量内为其余单据求最优可行解。
    # EDD 前缀条件要求：排在该单窗口内的伴随单总工时，连同该单自身，不超过其窗口；
    # 因此伴随单的可用容量同时受剩余工位分钟和该单窗口约束。
    # 若连“该单独占”都无法通过容量与窗口核对，属处置窗口不可行；
    # 否则该单本可排入，只是在风险最大化竞争中落选，记为容量不足等待。
    waiting_reasons = {}
    for rolling_item in actionable:
        if rolling_item.reference in selected:
            continue
        if rolling_item.request > min(budget, rolling_item.deadline):
            waiting_reasons[rolling_item.reference] = 'DEADLINE_INFEASIBLE'
            continue
        companions = [other for other in actionable
                      if other.reference != rolling_item.reference]
        companion_capacity = min(budget - rolling_item.request, rolling_item.deadline)
        companion_refs, _ = rolling_choose_schedule(companions, companion_capacity)
        companion_plan = [other for other in companions if other.reference in companion_refs]
        if rolling_edd_feasible([rolling_item, *companion_plan]):
            waiting_reasons[rolling_item.reference] = 'CAPACITY_SHORTFALL'
        else:
            waiting_reasons[rolling_item.reference] = 'DEADLINE_INFEASIBLE'

    rolling_sequence = 0
    for rolling_item in rolling_ranking(actionable):
        if rolling_item.reference in selected:
            rolling_sequence += 1
            quantities[rolling_item.area] += rolling_item.request
            placements[rolling_item.reference] = rolling_Placement(
                rolling_item, 'scheduled', rolling_item.request,
                rolling_sequence, ('CAPACITY_RESERVED',))
        else:
            reason = waiting_reasons[rolling_item.reference]
            placements[rolling_item.reference] = rolling_Placement(
                rolling_item, 'waiting', 0, None, (reason,))

    ordered = [placements[rolling_item.reference] for rolling_item in ranked]
    return rolling_reconcile(tuple(ordered), budget, quantities, objective)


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
