from .contracts import rolling_Signals

rolling_FEATURE_NAMES = ('rms_band', 'oil_heat', 'strip_speed', 'run_hours', 'load_rms', 'thermal_rise', 'fatigue_product', 'transient_load')


def rolling_derive(values):
    rolling_rms_band, rolling_oil_heat, rolling_strip_speed, rolling_run_hours = rolling_scaled_inputs(values)
    rolling_load_rms = rolling_rms_band*rolling_strip_speed
    rolling_thermal_rise = rolling_rms_band*rolling_oil_heat
    rolling_fatigue_product = rolling_oil_heat*rolling_run_hours
    rolling_transient_load = rolling_strip_speed*rolling_run_hours
    return (rolling_rms_band, rolling_oil_heat, rolling_strip_speed, rolling_run_hours,
            rolling_load_rms, rolling_thermal_rise, rolling_fatigue_product, rolling_transient_load)


def rolling_signal_row(ticket):
    rolling_derived = rolling_derive(ticket.readings)
    return rolling_Signals(ticket.reference, ticket.area, rolling_derived, ticket.readings, ticket.outcome, ticket.censored)


def rolling_scaled_inputs(values):
    rolling_rms_band, rolling_oil_heat, rolling_strip_speed, rolling_run_hours = values
    rolling_rms_band_fraction = (rolling_rms_band - 1.) / (28. - 1.)
    rolling_oil_heat_fraction = (rolling_oil_heat - 1.) / (23. - 1.)
    rolling_strip_speed_fraction = (rolling_strip_speed - 3.) / (48. - 3.)
    rolling_run_hours_fraction = (rolling_run_hours - 5.) / (50. - 5.)
    return rolling_rms_band_fraction, rolling_oil_heat_fraction, rolling_strip_speed_fraction, rolling_run_hours_fraction


def rolling_feature_facts(values):
    rolling_normalized = rolling_scaled_inputs(values)
    rolling_calculated = rolling_derive(values)
    return [{'field': name, 'raw': raw, 'position': round(rolling_pos, 4), 'derived': round(rolling_mix, 5)}
            for name, raw, rolling_pos, rolling_mix in zip(rolling_FEATURE_NAMES[:4], values, rolling_normalized, rolling_calculated[4:], strict=True)]
