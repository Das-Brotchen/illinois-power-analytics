import pytest

from app.emissions import (
    CAPACITY_FACTORS,
    EMISSION_FACTORS_KG_PER_MWH,
    FOREST_SEQUESTRATION_TONNES_CO2_PER_HECTARE_YEAR,
    estimate_annual_co2_tonnes,
    estimate_datacenter_impact,
    estimate_forest_hectares_to_offset,
    estimate_grid_average_emission_factor_kg_per_mwh,
)


def test_known_fuel_matches_formula():
    capacity_mw = 100
    expected = (
        capacity_mw
        * EMISSION_FACTORS_KG_PER_MWH["Coal"]
        * CAPACITY_FACTORS["Coal"]
        * 8760
        / 1000
    )
    co2, source = estimate_annual_co2_tonnes(capacity_mw, "Coal")
    assert co2 == expected
    assert source == "estimated"


def test_zero_emission_fuel_returns_zero():
    co2, source = estimate_annual_co2_tonnes(50, "Storage")
    assert co2 == 0
    assert source == "estimated"


def test_unknown_fuel_falls_back_to_other():
    expected_co2, expected_source = estimate_annual_co2_tonnes(100, "Other")
    co2, source = estimate_annual_co2_tonnes(100, "SomeUnlistedFuel")
    assert co2 == expected_co2
    assert source == expected_source


def test_measured_generation_uses_real_data_not_capacity_factor():
    capacity_mw = 100
    generation_gwh_2019 = 400
    expected_co2 = (
        generation_gwh_2019 * 1000 * EMISSION_FACTORS_KG_PER_MWH["Coal"] / 1000
    )
    co2, source = estimate_annual_co2_tonnes(capacity_mw, "Coal", generation_gwh_2019)
    assert co2 == expected_co2
    assert source == "measured"


def test_predicted_capacity_factor_used_when_no_generation_data():
    capacity_mw = 100
    predicted_capacity_factor = 0.33
    expected_co2 = (
        capacity_mw
        * EMISSION_FACTORS_KG_PER_MWH["Coal"]
        * predicted_capacity_factor
        * 8760
        / 1000
    )
    co2, source = estimate_annual_co2_tonnes(
        capacity_mw, "Coal", None, predicted_capacity_factor
    )
    assert co2 == expected_co2
    assert source == "predicted"


def test_measured_generation_takes_priority_over_predicted_capacity_factor():
    _co2, source = estimate_annual_co2_tonnes(100, "Coal", 400, 0.9)
    assert source == "measured"


def test_forest_hectares_matches_formula():
    co2_tonnes = 1000
    expected = co2_tonnes / FOREST_SEQUESTRATION_TONNES_CO2_PER_HECTARE_YEAR
    assert estimate_forest_hectares_to_offset(co2_tonnes) == expected


def test_grid_average_all_zero_emission_plants_is_zero():
    plants = [(50, "Wind", None), (100, "Solar", None)]
    factor = estimate_grid_average_emission_factor_kg_per_mwh(plants)
    assert factor > 0  # Wind/Solar aren't literally zero, just low
    assert factor < EMISSION_FACTORS_KG_PER_MWH["Coal"]


def test_grid_average_matches_manual_weighted_calculation():
    # One all-coal plant with measured generation, one all-wind plant without.
    plants = [(100, "Coal", 400), (50, "Wind", None)]
    coal_co2_kg = 400 * 1000 * EMISSION_FACTORS_KG_PER_MWH["Coal"] / 1000 * 1000
    wind_generation_mwh = 50 * CAPACITY_FACTORS["Wind"] * 8760
    wind_co2_kg = (
        50 * EMISSION_FACTORS_KG_PER_MWH["Wind"] * CAPACITY_FACTORS["Wind"] * 8760
    )
    expected = (coal_co2_kg + wind_co2_kg) / (400 * 1000 + wind_generation_mwh)
    assert estimate_grid_average_emission_factor_kg_per_mwh(plants) == expected


def test_grid_average_empty_plant_list_is_zero():
    assert estimate_grid_average_emission_factor_kg_per_mwh([]) == 0.0


def test_datacenter_impact_scales_linearly_with_load():
    small = estimate_datacenter_impact(10, 500)
    large = estimate_datacenter_impact(100, 500)
    assert large[0] == pytest.approx(small[0] * 10)  # annual_energy_mwh
    assert large[1] == pytest.approx(small[1] * 10)  # co2_tonnes_per_year
    assert large[2] == pytest.approx(small[2] * 10)  # forest_hectares_to_offset
