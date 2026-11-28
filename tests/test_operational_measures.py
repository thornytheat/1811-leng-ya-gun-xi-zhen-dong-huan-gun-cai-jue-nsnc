from millbearing.strip_features.derivations import rolling_derive,rolling_scaled_inputs
from millbearing.roll_crew.service import rolling_demand_and_limits

import pytest

rolling_READINGS = (14.5, 12.0, 25.5, 27.5)


def test_load_rms_at_working_midpoint():
    rolling_actual = rolling_derive(rolling_READINGS)[4]
    assert rolling_actual == pytest.approx(0.25)
    assert rolling_scaled_inputs(rolling_READINGS)[0] == pytest.approx(0.5)
    assert rolling_derive(rolling_READINGS)[0] == pytest.approx(0.5)

def test_thermal_rise_at_working_midpoint():
    rolling_actual = rolling_derive(rolling_READINGS)[5]
    assert rolling_actual == pytest.approx(0.25)
    assert rolling_scaled_inputs(rolling_READINGS)[1] == pytest.approx(0.5)
    assert rolling_derive(rolling_READINGS)[1] == pytest.approx(0.5)

def test_fatigue_product_at_working_midpoint():
    rolling_actual = rolling_derive(rolling_READINGS)[6]
    assert rolling_actual == pytest.approx(0.25)
    assert rolling_scaled_inputs(rolling_READINGS)[2] == pytest.approx(0.5)
    assert rolling_derive(rolling_READINGS)[2] == pytest.approx(0.5)

def test_transient_load_at_working_midpoint():
    rolling_actual = rolling_derive(rolling_READINGS)[7]
    assert rolling_actual == pytest.approx(0.25)
    assert rolling_scaled_inputs(rolling_READINGS)[3] == pytest.approx(0.5)
    assert rolling_derive(rolling_READINGS)[3] == pytest.approx(0.5)


def test_roll_crew_independent_dimension_capacity():
    rolling_required, rolling_minutes, threshold, rolling_rank, rolling_flags = rolling_demand_and_limits(rolling_READINGS,11.,(4.,16.))
    assert rolling_required == pytest.approx(15.0)
    assert rolling_minutes == 57
    assert rolling_required > 0 and rolling_minutes > 0
    assert not rolling_flags and rolling_rank > 0

def test_strip_features_source_boundaries():
    rolling_floor, rolling_ceiling = (1.0, 1.0, 3.0, 5.0), (28.0, 23.0, 48.0, 50.0)
    assert rolling_scaled_inputs(rolling_floor) == (0.,0.,0.,0.)
    assert rolling_scaled_inputs(rolling_ceiling) == (1.,1.,1.,1.)
    assert len(rolling_derive(rolling_floor)) == len(rolling_derive(rolling_ceiling)) == 8
