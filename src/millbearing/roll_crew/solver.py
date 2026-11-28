from .contracts import rolling_Plan
from ..profile import rolling_AREA_NAMES

# 容量型背包的权重均为整数分钟，浮点目标只用于比较，留一个保守的比较容差。
rolling_RISK_EPS = 1e-12


def rolling_ranking(items):
    """展示顺序：先状态大类，再按处置窗口、稳健风险和单号，保证结果与输入顺序无关。"""
    return sorted(items, key=lambda rolling_item: (
        bool(rolling_item.reasons),
        rolling_item.deadline,
        -round(rolling_item.robust_risk * 10),
        -rolling_item.priority,
        rolling_item.reference,
    ))


def rolling_edd_feasible(selected):
    """按最早处置窗口排序后，逐单核对累计工时是否都能按期完工。"""
    cumulative = 0
    for rolling_item in sorted(selected, key=lambda row: (row.deadline, row.reference)):
        cumulative += rolling_item.request
        if cumulative > rolling_item.deadline:
            return False
    return True


def rolling_prefer(candidate, incumbent):
    """目标值更大者胜；目标值持平时单号集合字典序更小者胜，保证方案可回放。"""
    candidate_value, candidate_refs = candidate
    incumbent_value, incumbent_refs = incumbent
    if candidate_value > incumbent_value + rolling_RISK_EPS:
        return True
    if candidate_value < incumbent_value - rolling_RISK_EPS:
        return False
    return tuple(sorted(candidate_refs)) < tuple(sorted(incumbent_refs))


def rolling_choose_schedule(actionable, budget):
    """
    带处置窗口约束的 0/1 背包：
      - 容量约束：入选单的工时之和不超过工位分钟；
      - 完工约束：按最早窗口排序时每个前缀都不超窗（EDD 可行条件）；
      - 目标：最大化入选单稳健风险（误差角点最低超限概率）之和。
    单据按 EDD 顺序处理：已存状态代表一个 EDD 可行前缀，加入当前单时
    只需新前缀的累计工时不超过当前单的处置窗口，更早的前缀不受影响。
    返回 (入选引用集合, 目标值)。
    """
    pool = tuple(sorted(actionable, key=lambda row: (row.deadline, row.reference)))
    # dp[c] = 恰好用 c 分钟时的 (目标值, 入选引用 frozenset)；不可达为 None。
    dp = [None] * (budget + 1)
    dp[0] = (0.0, frozenset())
    for rolling_item in pool:
        weight = rolling_item.request
        gain = rolling_item.robust_risk
        snapshot = tuple(dp)
        for used, state in enumerate(snapshot):
            if state is None:
                continue
            next_used = used + weight
            if next_used > budget or next_used > rolling_item.deadline:
                continue
            candidate = (state[0] + gain, state[1] | {rolling_item.reference})
            incumbent = dp[next_used]
            if incumbent is None or rolling_prefer(candidate, incumbent):
                dp[next_used] = candidate
    # 同值方案统一由 rolling_prefer 决定，做一次确定性归并。
    reachable = [state for state in dp if state is not None]
    winner = reachable[0]
    for state in reachable[1:]:
        if rolling_prefer(state, winner):
            winner = state
    best_value, best_refs = winner
    return set(best_refs), round(float(best_value), 12)


def rolling_reconcile(placements, budget, quantities, objective=0.0):
    rolling_booked = sum(rolling_item.units for rolling_item in placements)
    rolling_identifiers = {rolling_item.candidate.reference for rolling_item in placements}
    if len(rolling_identifiers) != len(placements):
        raise ValueError('方案中存在重复单号')
    if rolling_booked != sum(quantities.values()) or not 0 <= rolling_booked <= budget:
        raise ValueError('方案容量不守恒')
    rolling_scheduled = []
    for rolling_item in placements:
        if (rolling_item.state == 'scheduled') != (rolling_item.units > 0):
            raise ValueError('单据状态与预留量冲突')
        if rolling_item.units and rolling_item.units != rolling_item.candidate.request:
            raise ValueError('存在被拆分的业务单据')
        if rolling_item.state == 'scheduled':
            rolling_scheduled.append(rolling_item.candidate)
    if not rolling_edd_feasible(rolling_scheduled):
        raise ValueError('排程存在超处置窗口的单据')
    return rolling_Plan(budget, budget-rolling_booked, tuple(placements),
                 tuple((area, quantities[area]) for area in rolling_AREA_NAMES), round(float(objective), 12))
