from app.capacity_model import CapacityFactorModel, actual_capacity_factor


def test_actual_capacity_factor_matches_formula():
    # A 100 MW plant generating 438 GWh in a year ran at 50% of capacity
    # on average (438,000 MWh / (100 MW * 8760 h) = 0.5).
    assert actual_capacity_factor(100, 438) == 438 * 1000 / (100 * 8760)


def test_predicted_capacity_factor_is_within_valid_range():
    model = CapacityFactorModel()
    plants = [
        (100, "Coal", 400),
        (150, "Coal", 650),
        (50, "Wind", 150),
        (80, "Wind", 240),
    ]
    model.fit(plants)
    predicted = model.predict("Coal", 120)
    assert 0.0 <= predicted <= 1.0


def test_predicted_capacity_factor_distinguishes_fuel_types():
    model = CapacityFactorModel()
    plants = [
        (100, "Nuclear", 788),  # ~0.9 capacity factor
        (100, "Nuclear", 802),
        (100, "Solar", 219),  # ~0.25 capacity factor
        (100, "Solar", 230),
    ]
    model.fit(plants)
    nuclear_prediction = model.predict("Nuclear", 100)
    solar_prediction = model.predict("Solar", 100)
    assert nuclear_prediction > solar_prediction
