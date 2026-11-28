from collections import defaultdict
from datetime import timedelta
from .contracts import plating_Window


def plating_visible_versions(records, at):
    plating_active = {}
    for plating_record in records:
        if plating_record.happened > at or plating_record.received > at:
            continue
        current = plating_active.get(plating_record.reference)
        if current is None or (plating_record.revision, plating_record.received) > (current.revision, current.received):
            plating_active[plating_record.reference] = plating_record
    return tuple(sorted(plating_active.values(), key=lambda ticket: (ticket.happened, ticket.reference)))


def plating_classify_interval(records, low, high, gap):
    plating_visible = plating_visible_versions(records, high)
    candidates = [plating_record for plating_record in plating_visible if low <= plating_record.happened < high]
    plating_exclusions = []
    plating_available = []
    for item in candidates:
        plating_resolved = item.resolved
        if item.happened >= high - gap:
            plating_exclusions.append((item.reference, 'EMBARGO'))
        elif plating_resolved is None or plating_resolved >= high:
            plating_exclusions.append((item.reference, 'LABEL_NOT_MATURE'))
        else:
            plating_available.append(item)
    plating_seen = {item.reference for item in candidates}
    plating_delayed = defaultdict(list)
    for plating_record in records:
        if plating_record.reference not in plating_seen and low <= plating_record.happened < high and plating_record.received > high:
            plating_delayed[plating_record.reference].append(plating_record)
    plating_exclusions.extend((key, 'LATE_DELIVERY') for key in sorted(plating_delayed))
    return tuple(plating_available), tuple(plating_exclusions)


def plating_make_window(records, name, low, high, gap):
    plating_staged, plating_exclusions = plating_classify_interval(records, low, high, gap)
    return plating_Window(name, (low, high), plating_staged, plating_exclusions)


def plating_drop_overlaps(window, keys):
    plating_flagged = tuple((plating_record.reference, 'ALREADY_SEEN') for plating_record in window.booked if plating_record.reference in keys)
    plating_remaining = tuple(plating_record for plating_record in window.booked if plating_record.reference not in keys)
    return plating_Window(window.position, window.dates, plating_remaining, window.excluded + plating_flagged)


def plating_outstanding(records, at, trained):
    keys = {plating_record.reference for plating_record in records if plating_record.happened <= at}
    plating_visible = plating_visible_versions(records, at)
    live = tuple(ticket for ticket in plating_visible if ticket.reference not in trained
                 and (ticket.resolved is None or ticket.resolved > at))
    plating_carried = tuple(sorted(keys.difference(ticket.reference for ticket in plating_visible)))
    return live, plating_carried
