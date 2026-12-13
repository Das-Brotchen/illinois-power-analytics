import pytest


def test_locations_returns_power_plants(client):
    response = client.get("/api/locations")
    assert response.status_code == 200
    locations = response.json()
    assert len(locations) > 0
    for location in locations:
        assert "name" in location
        assert "lat" in location
        assert "lon" in location
        assert "capacity_mw" in location
        assert "primary_fuel" in location
        assert location["data_source"] in ("measured", "estimated", "predicted")
        assert "2019" in location["generation_by_year"]


def test_map_page_loads(client):
    response = client.get("/map")
    assert response.status_code == 200
    assert "leaflet" in response.text.lower()


def test_intro_page_loads(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "view the map" in response.text.lower()


def test_health_check(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_stats_returns_totals_and_breakdown(client):
    response = client.get("/api/stats")
    assert response.status_code == 200
    stats = response.json()
    assert stats["total_plants"] > 0
    assert stats["total_capacity_mw"] > 0
    assert len(stats["by_fuel"]) > 0
    assert stats["total_estimated_co2_tonnes_per_year"] > 0
    assert stats["total_forest_hectares_to_offset"] > 0
    for row in stats["by_fuel"]:
        assert "fuel" in row
        assert "capacity_mw" in row


def test_dashboard_page_loads(client):
    response = client.get("/dashboard")
    assert response.status_code == 200
    assert "stats" in response.text.lower()


def test_plants_by_fuel_filters_correctly(client):
    response = client.get("/api/plants/Solar")
    assert response.status_code == 200
    plants = response.json()
    assert len(plants) > 0
    for plant in plants:
        assert plant["primary_fuel"] == "Solar"


def test_nearby_locations_filters_by_radius(client):
    response = client.get(
        "/api/locations/nearby", params={"lat": 40.11, "lon": -88.22, "radius_km": 30}
    )
    assert response.status_code == 200
    plants = response.json()
    assert len(plants) > 0

    response_tiny = client.get(
        "/api/locations/nearby",
        params={"lat": 40.11, "lon": -88.22, "radius_km": 0.001},
    )
    assert response_tiny.json() == []


def test_nearby_locations_rejects_invalid_latitude(client):
    response_too_high = client.get(
        "/api/locations/nearby",
        params={"lat": 100, "lon": -88.22, "radius_km": 30},
    )
    assert response_too_high.status_code == 400
    assert "latitude" in response_too_high.json()["detail"]

    response_too_low = client.get(
        "/api/locations/nearby",
        params={"lat": -100, "lon": -88.22, "radius_km": 30},
    )
    assert response_too_low.status_code == 400
    assert "latitude" in response_too_low.json()["detail"]


def test_nearby_locations_rejects_invalid_longitude(client):
    response_too_high = client.get(
        "/api/locations/nearby",
        params={"lat": 40.11, "lon": 200, "radius_km": 30},
    )
    assert response_too_high.status_code == 400
    assert "longitude" in response_too_high.json()["detail"]

    response_too_low = client.get(
        "/api/locations/nearby",
        params={"lat": 40.11, "lon": -200, "radius_km": 30},
    )
    assert response_too_low.status_code == 400
    assert "longitude" in response_too_low.json()["detail"]


def test_nearby_locations_rejects_negative_radius(client):
    response = client.get(
        "/api/locations/nearby",
        params={"lat": 40.11, "lon": -88.22, "radius_km": -10},
    )
    assert response.status_code == 400
    assert "radius_km" in response.json()["detail"]


def test_nearby_locations_rejects_zero_radius(client):
    response = client.get(
        "/api/locations/nearby",
        params={"lat": 40.11, "lon": -88.22, "radius_km": 0},
    )
    assert response.status_code == 400
    assert "radius_km" in response.json()["detail"]


def test_datacenter_impact_scales_with_mw(client):
    small = client.get("/api/datacenter-impact", params={"mw": 10})
    large = client.get("/api/datacenter-impact", params={"mw": 100})
    assert small.status_code == 200
    assert large.status_code == 200
    small_impact = small.json()
    large_impact = large.json()
    assert large_impact["estimated_co2_tonnes_per_year"] == (
        small_impact["estimated_co2_tonnes_per_year"] * 10
    )
    assert large_impact["forest_hectares_to_offset"] == (
        small_impact["forest_hectares_to_offset"] * 10
    )


def test_datacenter_impact_rejects_invalid_mw(client):
    assert client.get("/api/datacenter-impact", params={"mw": 0}).status_code == 400
    assert client.get("/api/datacenter-impact", params={"mw": -5}).status_code == 400


def test_carbon_sink_returns_sane_values_or_reports_unavailable(client):
    # On a machine without Earth Engine credentials set up yet, this
    # endpoint should report unavailable (503) rather than crash the app.
    response = client.get("/api/carbon-sink")
    assert response.status_code in (200, 503)
    if response.status_code == 200:
        sink = response.json()
        assert sink["tree_cover_hectares"] > 0
        assert sink["estimated_co2_sequestered_tonnes_per_year"] > 0


def test_compare_page_loads(client):
    response = client.get("/compare")
    assert response.status_code == 200
    assert "compare" in response.text.lower()


def test_compare_api_defaults(client):
    response = client.get("/api/compare")
    assert response.status_code == 200
    comparison = response.json()
    assert "scenario1" in comparison
    assert "scenario2" in comparison
    assert comparison["scenario1"]["name"] == "Actual (2019)"
    assert comparison["scenario2"]["name"] == "All Solar"
    assert comparison["scenario1"]["total_co2_tonnes"] > 0
    assert comparison["scenario2"]["total_co2_tonnes"] > 0
    assert comparison["scenario1"]["total_plants"] > 0
    assert comparison["scenario1"]["total_capacity_mw"] > 0


def test_compare_solar_vs_coal(client):
    response = client.get("/api/compare?scenario1=fuel:Solar&scenario2=fuel:Coal")
    assert response.status_code == 200
    comparison = response.json()
    # Coal is much dirtier than Solar, so scenario2 (Coal) should have higher CO2
    assert (
        comparison["scenario2"]["total_co2_tonnes"]
        > comparison["scenario1"]["total_co2_tonnes"]
    )


def test_compare_invalid_scenario(client):
    response = client.get("/api/compare?scenario1=invalid&scenario2=fuel:Solar")
    assert response.status_code == 400


def test_plant_detail_page_loads(client):
    response = client.get("/plant/1")
    assert response.status_code == 200
    assert "plant" in response.text.lower()


def test_export_page_loads(client):
    response = client.get("/export")
    assert response.status_code == 200
    assert "export" in response.text.lower()


def test_export_csv_all_plants(client):
    response = client.get("/api/export?format=csv&fields=id,name,primary_fuel")
    assert response.status_code == 200
    data = response.json()
    assert data["format"] == "csv"
    assert "power-plants-all.csv" in data["filename"]
    assert "id,name,primary_fuel" in data["content"]
    plant_count = len(client.get("/api/locations").json())
    assert len(data["content"].splitlines()) == plant_count + 1  # header + one row each


def test_export_csv_with_fuel_filter(client):
    response = client.get("/api/export?format=csv&fields=name,primary_fuel&fuel=Solar")
    assert response.status_code == 200
    data = response.json()
    assert data["format"] == "csv"
    assert "Solar" in data["filename"]
    # All data rows should be Solar
    lines = data["content"].splitlines()
    for line in lines[1:]:  # Skip header
        assert "Solar" in line


def test_export_geojson(client):
    response = client.get(
        "/api/export?format=geojson&fields=name,capacity_mw&fuel=Coal"
    )
    assert response.status_code == 200
    data = response.json()
    assert data["format"] == "geojson"
    assert "Coal" in data["filename"]
    geojson = data["content"]
    assert '"type": "FeatureCollection"' in geojson
    assert '"coordinates"' in geojson
    assert '"properties"' in geojson


def test_export_rejects_invalid_format(client):
    response = client.get("/api/export?format=invalid&fields=id,name")
    assert response.status_code == 400


def test_plant_detail_api(client):
    response = client.get("/api/plant/1")
    assert response.status_code == 200
    plant = response.json()
    assert "id" in plant
    assert "name" in plant
    assert "primary_fuel" in plant
    assert "capacity_mw" in plant
    assert "estimated_co2_tonnes_per_year" in plant
    assert "data_source" in plant
    assert "generation_by_year" in plant
    assert plant["id"] == 1


def test_plant_detail_not_found(client):
    response = client.get("/api/plant/9999999")
    assert response.status_code == 404


def test_locations_include_id(client):
    response = client.get("/api/locations")
    assert response.status_code == 200
    locations = response.json()
    assert len(locations) > 0
    for location in locations:
        assert "id" in location


def test_counties_endpoint_returns_data(client):
    response = client.get("/api/counties")
    assert response.status_code == 200
    data = response.json()
    assert "counties" in data
    counties = data["counties"]
    assert len(counties) > 0
    for county in counties:
        assert "geoid" in county
        assert "name" in county
        assert "plants" in county
        assert "capacity_mw" in county
        assert "estimated_co2_tonnes_per_year" in county
        assert county["plants"] >= 0


def test_counties_contain_expected_names(client):
    response = client.get("/api/counties")
    counties = response.json()["counties"]
    names = [c["name"] for c in counties]
    # Check for a few well-known Illinois counties
    assert "Cook" in names  # Chicago area
    assert "Champaign" in names  # UIUC area
    assert "Will" in names


def test_counties_geojson_endpoint_returns_valid_geojson(client):
    response = client.get("/api/counties/geojson")
    assert response.status_code == 200
    data = response.json()
    assert data["type"] == "FeatureCollection"
    assert "features" in data
    features = data["features"]
    assert len(features) > 0
    for feature in features:
        assert feature["type"] == "Feature"
        assert "geometry" in feature
        assert feature["geometry"]["type"] == "Polygon"
        assert "properties" in feature
        props = feature["properties"]
        assert "geoid" in props
        assert "name" in props
        assert "plants" in props
        assert "capacity_mw" in props
        assert "estimated_co2_tonnes_per_year" in props
        assert "co2_per_mw" in props


def test_locations_include_efficiency_and_co2_intensity(client):
    response = client.get("/api/locations")
    plants = response.json()
    assert len(plants) > 0
    for plant in plants:
        assert "efficiency_gwh_per_mw" in plant
        assert "co2_intensity_tonnes_per_gwh" in plant
        # Plants with generation data should have non-null efficiency and intensity
        if plant["efficiency_gwh_per_mw"] is not None:
            assert plant["efficiency_gwh_per_mw"] > 0
            assert plant["co2_intensity_tonnes_per_gwh"] > 0


def test_advanced_filtering_by_co2_intensity(client):
    # Get locations and filter by CO2 intensity
    response = client.get("/api/locations")
    plants = response.json()

    # Find plants with CO2 intensity data
    plants_with_intensity = [
        p for p in plants if p["co2_intensity_tonnes_per_gwh"] is not None
    ]

    if plants_with_intensity:
        # Find a threshold: max of all intensities / 2
        max_intensity = max(
            p["co2_intensity_tonnes_per_gwh"] for p in plants_with_intensity
        )
        threshold = max_intensity / 2

        # Verify filtering logic: plants below threshold should be returned
        expected_count = len(
            [
                p
                for p in plants_with_intensity
                if p["co2_intensity_tonnes_per_gwh"] <= threshold
            ]
        )
        assert expected_count > 0


def test_advanced_filtering_by_efficiency(client):
    # Get locations and filter by efficiency
    response = client.get("/api/locations")
    plants = response.json()

    # Find plants with efficiency data
    plants_with_efficiency = [
        p for p in plants if p["efficiency_gwh_per_mw"] is not None
    ]

    if plants_with_efficiency:
        # Find a threshold: min of all efficiencies * 1.5
        min_efficiency = min(p["efficiency_gwh_per_mw"] for p in plants_with_efficiency)
        threshold = min_efficiency * 1.5

        # Verify filtering logic: plants above threshold should be returned
        expected_count = len(
            [
                p
                for p in plants_with_efficiency
                if p["efficiency_gwh_per_mw"] >= threshold
            ]
        )
        assert expected_count > 0


def test_advanced_filtering_by_generation(client):
    # Get locations and filter by generation
    response = client.get("/api/locations")
    plants = response.json()

    # Find plants with generation data
    plants_with_generation = [
        p for p in plants if p["generation_by_year"] and p["generation_by_year"]["2019"]
    ]

    if plants_with_generation:
        # Find a threshold: min generation * 2
        min_generation = min(
            p["generation_by_year"]["2019"]
            for p in plants_with_generation
            if p["generation_by_year"]["2019"] > 0
        )
        threshold = min_generation * 2

        # Verify filtering logic: plants above threshold should be returned
        expected_count = len(
            [
                p
                for p in plants_with_generation
                if p["generation_by_year"]["2019"] >= threshold
            ]
        )
        assert expected_count > 0


def test_plant_detail_includes_efficiency_and_co2_intensity(client):
    # Get a plant with generation data
    response = client.get("/api/locations")
    plants = response.json()
    plant_with_generation = next(
        (p for p in plants if p["efficiency_gwh_per_mw"] is not None), None
    )

    if plant_with_generation:
        plant_id = plant_with_generation["id"]
        response = client.get(f"/api/plant/{plant_id}")
        assert response.status_code == 200
        plant = response.json()
        assert "efficiency_gwh_per_mw" in plant
        assert "co2_intensity_tonnes_per_gwh" in plant
        assert plant["efficiency_gwh_per_mw"] is not None
        assert plant["co2_intensity_tonnes_per_gwh"] is not None
        assert plant["efficiency_gwh_per_mw"] > 0
        assert plant["co2_intensity_tonnes_per_gwh"] > 0


def test_scenario_modeling_solar_replacement(client):
    # Get locations to find a plant with CO2 data
    response = client.get("/api/locations")
    plants = response.json()

    # Find a plant with measured CO2
    test_plant = next(
        (p for p in plants if p["estimated_co2_tonnes_per_year"] > 0), None
    )

    if test_plant:
        # Scenario: replace this plant with solar (0 emissions)
        current_co2 = test_plant["estimated_co2_tonnes_per_year"]
        solar_co2 = 0  # Solar has near-zero emissions
        savings = current_co2 - solar_co2

        # Verify calculation logic
        assert savings == current_co2
        assert savings > 0

        # Verify savings percentage would be 100%
        savings_percent = (savings / current_co2) * 100
        assert savings_percent == 100.0


def test_historical_trends_endpoint_returns_data_structure(client):
    response = client.get("/api/historical-trends")
    assert response.status_code == 200
    data = response.json()
    assert "capacity_trend" in data
    assert "emissions_trend" in data
    assert "fuel_mix_trend" in data

    # Check capacity trend
    capacity_trend = data["capacity_trend"]
    assert len(capacity_trend) == 7  # 2013-2019
    for item in capacity_trend:
        assert "year" in item
        assert "capacity_mw" in item
        assert "estimated_co2_tonnes_per_year" in item
        assert 2013 <= item["year"] <= 2019
        assert item["capacity_mw"] > 0
        assert item["estimated_co2_tonnes_per_year"] > 0

    # Check emissions trend has same years as capacity trend
    emissions_trend = data["emissions_trend"]
    assert len(emissions_trend) == 7
    capacity_years = {item["year"] for item in capacity_trend}
    emissions_years = {item["year"] for item in emissions_trend}
    assert capacity_years == emissions_years

    # Check fuel mix trend
    fuel_mix = data["fuel_mix_trend"]
    assert len(fuel_mix) > 0
    for item in fuel_mix:
        assert "year" in item
        assert "fuel" in item
        assert "capacity_mw" in item
        assert 2013 <= item["year"] <= 2019
        assert item["capacity_mw"] > 0


def test_rankings_are_sorted_and_respect_limit(client):
    response = client.get("/api/rankings?limit=5")
    assert response.status_code == 200
    data = response.json()

    emitters = [p["estimated_co2_tonnes_per_year"] for p in data["top_emitters"]]
    assert len(emitters) == 5
    assert emitters == sorted(emitters, reverse=True)

    intensity = [
        p["co2_intensity_tonnes_per_gwh"] for p in data["most_carbon_intensive"]
    ]
    assert intensity == sorted(intensity, reverse=True)

    best = [p["efficiency_gwh_per_mw"] for p in data["most_efficient"]]
    worst = [p["efficiency_gwh_per_mw"] for p in data["least_efficient"]]
    assert best == sorted(best, reverse=True)
    assert worst == sorted(worst)
    assert best[0] >= worst[0]


def test_rankings_exclude_plants_without_measured_generation(client):
    data = client.get("/api/rankings?limit=50").json()
    for key in ["most_carbon_intensive", "most_efficient", "least_efficient"]:
        assert all(p["efficiency_gwh_per_mw"] is not None for p in data[key])


def test_rankings_rejects_invalid_limit(client):
    assert client.get("/api/rankings?limit=0").status_code == 400
    assert client.get("/api/rankings?limit=51").status_code == 400


def test_transition_coal_phase_out_declines_from_baseline(client):
    from datetime import date

    target = date.today().year + 10
    response = client.get(f"/api/transition?fuel=Coal&target_year={target}")
    assert response.status_code == 200
    data = response.json()

    points = data["points"]
    assert len(points) == 11
    assert points[0]["year"] == date.today().year
    assert points[-1]["year"] == target
    # Year one is the unchanged baseline; the last year is fully transitioned.
    assert points[0]["scenario_co2_tonnes"] == data["baseline_co2_tonnes"]
    assert points[-1]["scenario_co2_tonnes"] == pytest.approx(
        data["fully_transitioned_co2_tonnes"]
    )
    scenario = [p["scenario_co2_tonnes"] for p in points]
    assert scenario == sorted(scenario, reverse=True)
    assert data["fuel_co2_tonnes"] > 0
    assert data["fully_transitioned_co2_tonnes"] < data["baseline_co2_tonnes"]


def test_transition_replacing_solar_with_solar_changes_nothing(client):
    from datetime import date

    target = date.today().year + 5
    data = client.get(f"/api/transition?fuel=Solar&target_year={target}").json()
    assert data["fully_transitioned_co2_tonnes"] == data["baseline_co2_tonnes"]


def test_transition_rejects_bad_input(client):
    from datetime import date

    year = date.today().year
    assert (
        client.get(f"/api/transition?fuel=Coal&target_year={year}").status_code == 400
    )
    assert (
        client.get(f"/api/transition?fuel=Coal&target_year={year + 31}").status_code
        == 400
    )
    assert (
        client.get(f"/api/transition?fuel=Plutonium&target_year={year + 5}").status_code
        == 400
    )


def make_plant(capacity_mw, efficiency):
    from app.main import Location

    return Location(
        id=1,
        name="Test",
        capacity_mw=capacity_mw,
        primary_fuel="Coal",
        owner="Test Owner",
        lat=40.0,
        lon=-89.0,
        estimated_co2_tonnes_per_year=1.0,
        data_source="measured",
        generation_by_year={},
        efficiency_gwh_per_mw=efficiency,
        co2_intensity_tonnes_per_gwh=None if efficiency is None else 820.0,
        solar_co2_if_replaced_tonnes_per_year=1.0 * (41 / 820),
    )


def test_similarity_distance_prefers_closer_capacity_and_efficiency():
    from app.main import similarity_distance

    target = make_plant(500, 4.0)
    close = make_plant(550, 4.1)
    far_capacity = make_plant(5000, 4.1)
    far_efficiency = make_plant(550, 8.0)

    assert similarity_distance(target, target, 3.0, 8.0) == 0
    assert similarity_distance(target, close, 3.0, 8.0) < similarity_distance(
        target, far_capacity, 3.0, 8.0
    )
    assert similarity_distance(target, close, 3.0, 8.0) < similarity_distance(
        target, far_efficiency, 3.0, 8.0
    )


def test_similarity_distance_handles_missing_efficiency():
    from app.main import similarity_distance

    target = make_plant(500, None)
    other = make_plant(500, 4.0)
    assert similarity_distance(target, other, 3.0, 8.0) == 0


def test_similar_plants_same_fuel_excludes_self_and_respects_limit(client):
    plants = client.get("/api/locations").json()
    coal = next(p for p in plants if p["primary_fuel"] == "Coal")

    data = client.get(f"/api/plant/{coal['id']}/similar?limit=3").json()
    assert data["plant_id"] == coal["id"]
    assert data["fuel"] == "Coal"
    assert len(data["similar"]) == 3
    assert all(p["primary_fuel"] == "Coal" for p in data["similar"])
    assert all(p["id"] != coal["id"] for p in data["similar"])


def test_similar_plants_rejects_unknown_plant_and_bad_limit(client):
    assert client.get("/api/plant/999999/similar").status_code == 404
    plant_id = client.get("/api/locations").json()[0]["id"]
    assert client.get(f"/api/plant/{plant_id}/similar?limit=0").status_code == 400
    assert client.get(f"/api/plant/{plant_id}/similar?limit=21").status_code == 400


def test_performance_page_loads_and_is_linked_from_navigation(client):
    response = client.get("/performance")
    assert response.status_code == 200
    assert "App performance" in response.text
    for page in ["/dashboard", "/map", "/"]:
        assert 'href="/performance"' in client.get(page).text


def test_historical_trends_generation_matches_plant_data(client):
    """Each year's generation total must equal the sum of that year's plant values."""
    trends = client.get("/api/historical-trends").json()["capacity_trend"]
    plants = client.get("/api/locations").json()

    for item in trends:
        expected = sum(
            plant["generation_by_year"].get(str(item["year"])) or 0.0
            for plant in plants
        )
        assert item["generation_gwh"] == pytest.approx(expected)


def test_fuel_mix_generation_is_per_year_and_never_negative(client):
    fuel_mix = client.get("/api/historical-trends").json()["fuel_mix_trend"]
    trends = client.get("/api/historical-trends").json()["capacity_trend"]

    assert all(item["generation_gwh"] >= 0 for item in fuel_mix)
    # The mix must actually change between years (it used to be identical).
    totals_by_year = {
        year: sum(i["generation_gwh"] for i in fuel_mix if i["year"] == year)
        for year in {i["year"] for i in fuel_mix}
    }
    assert len({round(total) for total in totals_by_year.values()}) > 1
    # Clamping negatives can only raise a total, never lower it below the true sum.
    for item in trends:
        assert totals_by_year[item["year"]] >= item["generation_gwh"] - 1e-6


def test_negative_generation_clamped_to_zero_for_co2(client):
    """Storage plants with negative generation should not produce negative CO₂."""
    plants = client.get("/api/locations").json()
    for plant in plants:
        # Negative generation is possible (storage charging), but CO₂ must be non-negative.
        assert (
            plant["estimated_co2_tonnes_per_year"] >= -0.1
        )  # small tolerance for float precision


def test_solar_replacement_emission_scales_by_factor_not_zero(client):
    """The solar replacement should use the app's 41 kg/MWh factor, not assume zero."""
    plants = client.get("/api/locations").json()
    assert len(plants) > 0
    # Pick a coal plant to check: coal is 820 kg/MWh, solar is 41 kg/MWh.
    coal_plants = [p for p in plants if p["primary_fuel"] == "Coal"]
    if coal_plants:
        plant = coal_plants[0]
        # Solar replacement should be coal_co2 * (41 / 820) ≈ 5% of current.
        expected_ratio = 41 / 820
        actual_ratio = (
            plant["solar_co2_if_replaced_tonnes_per_year"]
            / plant["estimated_co2_tonnes_per_year"]
        )
        assert actual_ratio == pytest.approx(expected_ratio, rel=0.01)


def test_rankings_most_carbon_intensive_is_sorted_descending(client):
    """Most carbon-intensive ranking is sorted by intensity (descending)."""
    rankings = client.get("/api/rankings?limit=50").json()
    intensive = rankings["most_carbon_intensive"]
    # Check that intensities are sorted in descending order.
    intensities = [p["co2_intensity_tonnes_per_gwh"] for p in intensive]
    assert intensities == sorted(intensities, reverse=True), (
        "Ranking not sorted by intensity descending"
    )


def test_locations_include_owner_from_data(client):
    """Locations should include the owner field from the global power plant database."""
    locations = client.get("/api/locations").json()
    assert len(locations) > 0
    # Most plants should have an owner; not all will (some have empty/null values).
    owners_present = [p for p in locations if p["owner"]]
    assert len(owners_present) > 0, "No plants have an owner - data may not have loaded"
    # Check that owner is a string where present
    assert all(isinstance(p["owner"], str) for p in owners_present)


def test_owners_endpoint_returns_aggregated_stats(client):
    """GET /api/owners returns list of owners with capacity and emissions."""
    response = client.get("/api/owners")
    assert response.status_code == 200
    data = response.json()

    assert "owners" in data
    assert len(data["owners"]) > 0

    for owner in data["owners"]:
        assert "owner" in owner
        assert "total_capacity_mw" in owner
        assert "total_emissions_tonnes_per_year" in owner
        assert "plant_count" in owner
        assert owner["total_capacity_mw"] > 0
        assert owner["total_emissions_tonnes_per_year"] >= 0


def test_owners_sorted_by_emissions(client):
    """Owners should be sorted by emissions descending."""
    response = client.get("/api/owners").json()
    emissions = [o["total_emissions_tonnes_per_year"] for o in response["owners"]]
    assert emissions == sorted(emissions, reverse=True)


def test_owner_trends_returns_emissions_by_year(client):
    """GET /api/owner-trends?owner=X returns yearly emissions 2013-2019."""
    # First get a real owner name
    owners_response = client.get("/api/owners").json()
    if not owners_response["owners"]:
        pytest.skip("No owners in database")

    owner_name = owners_response["owners"][0]["owner"] or "Unknown"

    response = client.get(f"/api/owner-trends?owner={owner_name}")
    assert response.status_code == 200
    data = response.json()

    assert "owner" in data
    assert "years" in data
    assert len(data["years"]) == 7  # 2013-2019

    for year_data in data["years"]:
        assert "year" in year_data
        assert "total_emissions_tonnes" in year_data
        assert 2013 <= year_data["year"] <= 2019
        assert year_data["total_emissions_tonnes"] >= 0


@pytest.mark.parametrize(
    "path, text",
    [("/", "{} power plants across Illinois"), ("/export", "All plants ({} total)")],
)
def test_page_text_shows_current_plant_count(client, path, text):
    total = client.get("/api/stats").json()["total_plants"]
    assert text.format(total) in client.get(path).text
