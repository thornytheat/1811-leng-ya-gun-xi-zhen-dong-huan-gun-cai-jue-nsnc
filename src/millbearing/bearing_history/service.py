from datetime import timedelta
from .contracts import rolling_Replay
from .timeline import rolling_make_window, rolling_drop_overlaps, rolling_outstanding, rolling_visible_versions


def rolling_for_decision(records, clock):
    records = tuple(records)
    gap = timedelta(hours=clock.embargo_hours)
    rolling_fit = rolling_make_window(records, '训练', clock.opened, clock.fit_end, gap)
    if rolling_fit.count() < 12:
        raise ValueError('已成熟的训练单据少于 12 条')
    rolling_cal = rolling_make_window(records, '校准', clock.fit_end, clock.calibration_end, gap)
    rolling_cal = rolling_drop_overlaps(rolling_cal, rolling_fit.row_keys())
    rolling_audit = rolling_make_window(records, '留出', clock.calibration_end, clock.scored, gap)
    rolling_observed = rolling_fit.row_keys() | rolling_cal.row_keys()
    rolling_audit = rolling_drop_overlaps(rolling_audit, rolling_observed)
    live, rolling_carried = rolling_outstanding(records, clock.scored, rolling_observed | rolling_audit.row_keys())
    return rolling_Replay(rolling_fit, rolling_cal, rolling_audit, live, rolling_carried)


def rolling_revision_chain(records, reference, at):
    rolling_relevant = tuple(sorted((row for row in records if row.reference == reference), key=lambda row: row.revision))
    rolling_visible = rolling_visible_versions(rolling_relevant, at)
    rolling_winner = rolling_visible[0].revision if rolling_visible else None
    return tuple({**row.public(), 'state': '未到达' if row.received > at else
                  '使用中' if row.revision == rolling_winner else '已替代'}
                 for row in rolling_relevant)


def rolling_embargo_audit(replay):
    rolling_groups = [replay.fit, replay.calibration, replay.audit]
    return {'windows': replay.sections(), 'eligible': sum(rolling_group.count() for rolling_group in rolling_groups),
            'pending_delivery': list(replay.carried),
            'label_not_mature': sum(rolling_reason == 'LABEL_NOT_MATURE' for rolling_group in rolling_groups for _, rolling_reason in rolling_group.excluded)}


def rolling_clock_diagnostics(records, replay, clock):
    from collections import Counter
    from .timeline import rolling_visible_versions
    rolling_active = rolling_visible_versions(records, clock.scored)
    rolling_by_key = {ticket.reference: ticket for ticket in rolling_active}
    rolling_transitions = Counter()
    rolling_changes = []
    for rolling_record in sorted(records, key=lambda rolling_item:(rolling_item.reference,rolling_item.revision)):
        if rolling_record.received > clock.scored or rolling_record.happened > clock.scored:
            rolling_transitions['FUTURE'] += 1
            rolling_visible = rolling_by_key.get(rolling_record.reference)
            if rolling_visible:
                rolling_changes.append({'reference':rolling_visible.reference,'active_version':rolling_visible.revision,
                                'excluded_revision':rolling_record.revision,'received':rolling_record.received.isoformat()})
        elif rolling_by_key[rolling_record.reference].revision != rolling_record.revision:
            rolling_transitions['SUPERSEDED'] += 1
        elif rolling_record.resolved and rolling_record.resolved <= clock.scored:
            rolling_transitions['CLOSED'] += 1
        else:
            rolling_transitions['OPEN'] += 1
    return {'by_status':dict(rolling_transitions),'changes':rolling_changes,'total':sum(rolling_transitions.values()),
            'queued':len(replay.live),'oldest_live':min((r.happened.isoformat() for r in replay.live),default=None)}
def rolling_cutoff_comparison(records,reference,at,other):
    rolling_earlier = rolling_revision_chain(records,reference,min(at,other))
    rolling_later = rolling_revision_chain(records,reference,max(at,other))
    rolling_selected = lambda values: next((row for row in values if row['state']=='使用中'),None)
    return {'before':rolling_selected(rolling_earlier),'after':rolling_selected(rolling_later),'changed':rolling_selected(rolling_earlier)!=rolling_selected(rolling_later)}
