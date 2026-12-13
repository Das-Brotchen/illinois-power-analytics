# 排放係數:每 MWh 發電量對應多少 kg CO2e(IPCC/NREL 生命週期中位數,g/kWh 數值上等於 kg/MWh)
EMISSION_FACTORS_KG_PER_MWH = {
    "Coal": 820,
    "Oil": 650,
    "Gas": 490,
    "Cogeneration": 490,
    "Biomass": 230,
    "Waste": 230,
    "Geothermal": 38,
    "Solar": 41,
    "Hydro": 24,
    "Nuclear": 12,
    "Wind": 11,
    "Storage": 0,
    "Other": 400,  # Storage 不是發電源;Other 用保守的中間值
}

# 容量因子:典型年平均發電量 / 裝機容量(EIA 美國平均值,粗估)
CAPACITY_FACTORS = {
    "Coal": 0.48,
    "Oil": 0.10,
    "Gas": 0.50,
    "Cogeneration": 0.50,
    "Nuclear": 0.92,
    "Biomass": 0.55,
    "Waste": 0.75,
    "Geothermal": 0.75,
    "Solar": 0.25,
    "Wind": 0.35,
    "Hydro": 0.40,
    "Storage": 0.0,
    "Other": 0.40,
}


def estimate_annual_co2_tonnes(
    capacity_mw: float,
    primary_fuel: str,
    generation_gwh_2019: float | None = None,
    predicted_capacity_factor: float | None = None,
) -> tuple[float, str]:
    emi = EMISSION_FACTORS_KG_PER_MWH.get(
        primary_fuel, EMISSION_FACTORS_KG_PER_MWH["Other"]
    )
    if generation_gwh_2019 is not None:
        # Storage plants and batteries may have negative generation (charging).
        # Clamp to zero so CO₂ estimates stay non-negative.
        generation_mwh = max(0, generation_gwh_2019) * 1000
        co2_tonnes = generation_mwh * emi / 1000
        source = "measured"
    elif predicted_capacity_factor is not None:
        co2_tonnes = capacity_mw * emi * predicted_capacity_factor * 8760 / 1000
        source = "predicted"
    else:
        cap = CAPACITY_FACTORS.get(primary_fuel, CAPACITY_FACTORS["Other"])
        co2_tonnes = capacity_mw * emi * cap * 8760 / 1000
        source = "estimated"

    return co2_tonnes, source


# 溫帶森林每公頃每年可吸收的CO2量(公噸),USDA森林局估計中位數
FOREST_SEQUESTRATION_TONNES_CO2_PER_HECTARE_YEAR = 2.6


def estimate_forest_hectares_to_offset(co2_tonnes_per_year: float) -> float:
    return co2_tonnes_per_year / FOREST_SEQUESTRATION_TONNES_CO2_PER_HECTARE_YEAR


def estimate_grid_average_emission_factor_kg_per_mwh(
    plants: list[tuple[float, str, float | None]],
) -> float:
    """Weighted-average kg CO2e per MWh across a list of
    (capacity_mw, primary_fuel, generation_gwh_2019) tuples, i.e. how dirty
    the grid is on average once every plant's own mix is accounted for.
    """
    total_co2_kg = 0.0
    total_generation_mwh = 0.0
    for capacity_mw, primary_fuel, generation_gwh_2019 in plants:
        co2_tonnes, _ = estimate_annual_co2_tonnes(
            capacity_mw, primary_fuel, generation_gwh_2019
        )
        total_co2_kg += co2_tonnes * 1000
        if generation_gwh_2019 is not None:
            total_generation_mwh += generation_gwh_2019 * 1000
        else:
            cap = CAPACITY_FACTORS.get(primary_fuel, CAPACITY_FACTORS["Other"])
            total_generation_mwh += capacity_mw * cap * 8760

    if total_generation_mwh == 0:
        return 0.0
    return total_co2_kg / total_generation_mwh


def estimate_datacenter_impact(
    mw: float, grid_emission_factor_kg_per_mwh: float
) -> tuple[float, float, float]:
    """A data center is assumed to draw a steady `mw` load around the
    clock (close to how real data centers actually run), powered by the
    grid-average emission factor rather than any one plant's fuel type.
    Returns (annual_energy_mwh, co2_tonnes_per_year, forest_hectares_to_offset).
    """
    annual_energy_mwh = mw * 8760
    co2_tonnes_per_year = annual_energy_mwh * grid_emission_factor_kg_per_mwh / 1000
    forest_hectares = estimate_forest_hectares_to_offset(co2_tonnes_per_year)
    return annual_energy_mwh, co2_tonnes_per_year, forest_hectares
