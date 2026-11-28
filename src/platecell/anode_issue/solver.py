from collections import Counter, defaultdict, deque
from .contracts import plating_Placement, plating_Plan
from ..profile import plating_AREA_NAMES

def plating_ranking(items):
    """Reserve scarce equipment by expected benefit per unit, then earliest deadline."""
    def sort_key(item):
        return bool(item.reasons), -item.priority / item.request, item.deadline, item.reference
    return sorted(items, key=sort_key)


def plating_reconcile(placements, budget, quantities):
    plating_booked = sum(item.units for item in placements)
    plating_identifiers = {item.candidate.reference for item in placements}
    if len(plating_identifiers) != len(placements):
        raise ValueError('方案中存在重复单号')
    if plating_booked != sum(quantities.values()) or not 0 <= plating_booked <= budget:
        raise ValueError('方案容量不守恒')
    for item in placements:
        if (item.state == 'scheduled') != (item.units > 0):
            raise ValueError('单据状态与预留量冲突')
        if item.units and item.units != item.candidate.request:
            raise ValueError('存在被拆分的业务单据')
    return plating_Plan(budget, budget-plating_booked, tuple(placements), tuple((area, quantities[area]) for area in plating_AREA_NAMES))
