from collections import Counter
from .contracts import plating_Placement
from .rules import plating_judge, plating_demand_and_limits
from .solver import plating_ranking, plating_reconcile
from ..profile import plating_AREA_NAMES


def plating_build_plan(candidates, budget, excluded=()):
    if not isinstance(budget, int) or isinstance(budget,bool) or not 0 <= budget <= 5000:
        raise ValueError('可用容量须为 0 至 5000 的整数')
    scope = set(excluded)
    if scope.difference(plating_AREA_NAMES):
        raise ValueError('不可用分区不存在')
    plating_remaining = budget
    quantities = Counter()
    placements = []
    plating_sequence = 0
    for item in plating_ranking(candidates):
        if item.reasons:
            plating_placement = plating_Placement(item,'manual',0,None,item.reasons)
        elif item.area in scope:
            plating_placement = plating_Placement(item,'held',0,None,('AREA_UNAVAILABLE',))
        elif item.prediction < item.cutoff:
            plating_placement = plating_Placement(item,'monitor',0,None,('BELOW_ACTION_THRESHOLD',))
        elif item.request > plating_remaining:
            plating_placement = plating_Placement(item,'waiting',0,None,('CAPACITY_SHORTFALL',))
        else:
            plating_sequence += 1
            plating_remaining -= item.request
            quantities[item.area] += item.request
            plating_placement = plating_Placement(item,'scheduled',item.request,plating_sequence,('CAPACITY_RESERVED',))
        placements.append(plating_placement)
    return plating_reconcile(placements,budget,quantities)


def plating_affected(before, after):
    plating_previous = {item.candidate.reference: item for item in before.queue}
    if set(plating_previous) != {item.candidate.reference for item in after.queue}:
        raise ValueError('待比较方案不属于同一批单据')
    return [{'reference': item.candidate.reference,'from': plating_previous[item.candidate.reference].state,
             'to': item.state, 'units_delta': item.units-plating_previous[item.candidate.reference].units}
            for item in after.queue if item.state != plating_previous[item.candidate.reference].state or item.units != plating_previous[item.candidate.reference].units]


def plating_reserve_sensitivity(candidates, budget, scope):
    plating_pool = tuple(candidates)
    plating_scenarios = sorted({0, max(0,budget//2), budget, min(5000,budget+max(1,budget//4))})
    plating_previous = None
    plating_output = []
    for plating_tests in plating_scenarios:
        plating_projected = plating_build_plan(plating_pool,plating_tests,scope)
        plating_totals = plating_projected.summary()
        plating_winner = {plating_job.candidate.reference for plating_job in plating_projected.queue if plating_job.state=='scheduled'}
        plating_output.append({'capacity':plating_tests,'used':plating_totals['used'],'remaining':plating_totals['remaining'],
                       'routed':sorted(plating_winner),'gained':sorted(plating_winner-plating_previous) if plating_previous is not None else [],
                       'lost':sorted(plating_previous-plating_winner) if plating_previous is not None else []})
        plating_previous = plating_winner
    return plating_output


def plating_availability_impact(candidates, budget):
    plating_frozen = tuple(candidates)
    plating_actual = plating_build_plan(plating_frozen,budget)
    plating_studies = []
    for area in plating_AREA_NAMES:
        plating_withheld = plating_build_plan(plating_frozen,budget,[area])
        plating_changes = plating_affected(plating_actual,plating_withheld)
        plating_studies.append({'area':area,'released':plating_actual.remaining-plating_withheld.remaining,
                        'affected':len(plating_changes),'released_from_area':dict(plating_actual.area_usage)[area],
                        'newly_scheduled':sum(row['to']=='scheduled' and row['from']!='scheduled' for row in plating_changes)})
    return plating_studies
