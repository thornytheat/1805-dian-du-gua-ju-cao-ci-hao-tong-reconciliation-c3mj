from datetime import timedelta
from .contracts import plating_Replay
from .timeline import plating_make_window, plating_drop_overlaps, plating_outstanding, plating_visible_versions


def plating_for_decision(records, clock):
    records = tuple(records)
    gap = timedelta(hours=clock.embargo_hours)
    plating_fit = plating_make_window(records, '训练', clock.opened, clock.fit_end, gap)
    if plating_fit.count() < 12:
        raise ValueError('已成熟的训练单据少于 12 条')
    plating_cal = plating_make_window(records, '校准', clock.fit_end, clock.calibration_end, gap)
    plating_cal = plating_drop_overlaps(plating_cal, plating_fit.row_keys())
    plating_audit = plating_make_window(records, '留出', clock.calibration_end, clock.scored, gap)
    plating_observed = plating_fit.row_keys() | plating_cal.row_keys()
    plating_audit = plating_drop_overlaps(plating_audit, plating_observed)
    live, plating_carried = plating_outstanding(records, clock.scored, plating_observed | plating_audit.row_keys())
    return plating_Replay(plating_fit, plating_cal, plating_audit, live, plating_carried)


def plating_revision_chain(records, reference, at):
    plating_relevant = tuple(sorted((row for row in records if row.reference == reference), key=lambda row: row.revision))
    plating_visible = plating_visible_versions(plating_relevant, at)
    plating_winner = plating_visible[0].revision if plating_visible else None
    return tuple({**row.public(), 'state': '未到达' if row.received > at else
                  '使用中' if row.revision == plating_winner else '已替代'}
                 for row in plating_relevant)


def plating_embargo_audit(replay):
    plating_groups = [replay.fit, replay.calibration, replay.audit]
    return {'windows': replay.sections(), 'eligible': sum(plating_group.count() for plating_group in plating_groups),
            'pending_delivery': list(replay.carried),
            'label_not_mature': sum(plating_reason == 'LABEL_NOT_MATURE' for plating_group in plating_groups for _, plating_reason in plating_group.excluded)}


def plating_clock_diagnostics(records, replay, clock):
    from collections import Counter
    from .timeline import plating_visible_versions
    plating_active = plating_visible_versions(records, clock.scored)
    plating_by_key = {ticket.reference: ticket for ticket in plating_active}
    plating_transitions = Counter()
    plating_changes = []
    for plating_record in sorted(records, key=lambda item:(item.reference,item.revision)):
        if plating_record.received > clock.scored or plating_record.happened > clock.scored:
            plating_transitions['FUTURE'] += 1
            plating_visible = plating_by_key.get(plating_record.reference)
            if plating_visible:
                plating_changes.append({'reference':plating_visible.reference,'active_version':plating_visible.revision,
                                'excluded_revision':plating_record.revision,'received':plating_record.received.isoformat()})
        elif plating_by_key[plating_record.reference].revision != plating_record.revision:
            plating_transitions['SUPERSEDED'] += 1
        elif plating_record.resolved and plating_record.resolved <= clock.scored:
            plating_transitions['CLOSED'] += 1
        else:
            plating_transitions['OPEN'] += 1
    return {'by_status':dict(plating_transitions),'changes':plating_changes,'total':sum(plating_transitions.values()),
            'queued':len(replay.live),'oldest_live':min((r.happened.isoformat() for r in replay.live),default=None)}
def plating_cutoff_comparison(records,reference,at,other):
    plating_earlier = plating_revision_chain(records,reference,min(at,other))
    plating_later = plating_revision_chain(records,reference,max(at,other))
    plating_selected = lambda values: next((row for row in values if row['state']=='使用中'),None)
    return {'before':plating_selected(plating_earlier),'after':plating_selected(plating_later),'changed':plating_selected(plating_earlier)!=plating_selected(plating_later)}
