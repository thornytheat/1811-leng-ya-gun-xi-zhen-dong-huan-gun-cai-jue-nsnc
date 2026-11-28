from collections import defaultdict
from datetime import timedelta
from .contracts import rolling_Window


def rolling_visible_versions(records, at):
    rolling_active = {}
    for rolling_record in records:
        if rolling_record.happened > at or rolling_record.received > at:
            continue
        current = rolling_active.get(rolling_record.reference)
        if current is None or (rolling_record.revision, rolling_record.received) > (current.revision, current.received):
            rolling_active[rolling_record.reference] = rolling_record
    return tuple(sorted(rolling_active.values(), key=lambda ticket: (ticket.happened, ticket.reference)))


def rolling_classify_interval(records, low, high, gap):
    rolling_visible = rolling_visible_versions(records, high)
    candidates = [rolling_record for rolling_record in rolling_visible if low <= rolling_record.happened < high]
    rolling_exclusions = []
    rolling_available = []
    for rolling_item in candidates:
        rolling_resolved = rolling_item.resolved
        if rolling_item.happened >= high - gap:
            rolling_exclusions.append((rolling_item.reference, 'EMBARGO'))
        elif rolling_resolved is None or rolling_resolved >= high:
            rolling_exclusions.append((rolling_item.reference, 'LABEL_NOT_MATURE'))
        else:
            rolling_available.append(rolling_item)
    rolling_seen = {rolling_item.reference for rolling_item in candidates}
    rolling_delayed = defaultdict(list)
    for rolling_record in records:
        if rolling_record.reference not in rolling_seen and low <= rolling_record.happened < high and rolling_record.received > high:
            rolling_delayed[rolling_record.reference].append(rolling_record)
    rolling_exclusions.extend((key, 'LATE_DELIVERY') for key in sorted(rolling_delayed))
    return tuple(rolling_available), tuple(rolling_exclusions)


def rolling_make_window(records, name, low, high, gap):
    rolling_staged, rolling_exclusions = rolling_classify_interval(records, low, high, gap)
    return rolling_Window(name, (low, high), rolling_staged, rolling_exclusions)


def rolling_drop_overlaps(window, keys):
    rolling_flagged = tuple((rolling_record.reference, 'ALREADY_SEEN') for rolling_record in window.booked if rolling_record.reference in keys)
    rolling_remaining = tuple(rolling_record for rolling_record in window.booked if rolling_record.reference not in keys)
    return rolling_Window(window.position, window.dates, rolling_remaining, window.excluded + rolling_flagged)


def rolling_outstanding(records, at, trained):
    keys = {rolling_record.reference for rolling_record in records if rolling_record.happened <= at}
    rolling_visible = rolling_visible_versions(records, at)
    live = tuple(ticket for ticket in rolling_visible if ticket.reference not in trained
                 and (ticket.resolved is None or ticket.resolved > at))
    rolling_carried = tuple(sorted(keys.difference(ticket.reference for ticket in rolling_visible)))
    return live, rolling_carried
