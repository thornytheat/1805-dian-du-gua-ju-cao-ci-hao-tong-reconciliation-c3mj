from .contracts import plating_Signals

plating_FEATURE_NAMES = ('rack_area', 'amp_hours', 'conductivity', 'rinse_count', 'effective_area', 'coulomb_load', 'dragout_loss', 'ammeter_balance')


def plating_derive(values):
    plating_rack_area, plating_amp_hours, plating_conductivity, plating_rinse_count = plating_scaled_inputs(values)
    plating_effective_area = plating_rack_area*plating_conductivity
    plating_coulomb_load = plating_amp_hours*(.4+plating_rack_area)
    plating_dragout_loss = plating_rack_area*plating_rinse_count
    plating_ammeter_balance = abs(plating_amp_hours-plating_conductivity)
    return (plating_rack_area, plating_amp_hours, plating_conductivity, plating_rinse_count,
            plating_effective_area, plating_coulomb_load, plating_dragout_loss, plating_ammeter_balance)


def plating_signal_row(ticket):
    plating_derived = plating_derive(ticket.readings)
    return plating_Signals(ticket.reference, ticket.area, plating_derived, ticket.readings, ticket.outcome, ticket.censored)


def plating_scaled_inputs(values):
    plating_rack_area, plating_amp_hours, plating_conductivity, plating_rinse_count = values
    plating_rack_area_fraction = (plating_rack_area - 5.) / (68. - 5.)
    plating_amp_hours_fraction = (plating_amp_hours - 10.) / (56. - 10.)
    plating_conductivity_fraction = (plating_conductivity - 1.) / (24. - 1.)
    plating_rinse_count_fraction = (plating_rinse_count - 0.) / (11. - 0.)
    return plating_rack_area_fraction, plating_amp_hours_fraction, plating_conductivity_fraction, plating_rinse_count_fraction


def plating_feature_facts(values):
    plating_normalized = plating_scaled_inputs(values)
    plating_calculated = plating_derive(values)
    return [{'field': name, 'raw': raw, 'position': round(plating_pos, 4), 'derived': round(plating_mix, 5)}
            for name, raw, plating_pos, plating_mix in zip(plating_FEATURE_NAMES[:4], values, plating_normalized, plating_calculated[4:], strict=True)]
