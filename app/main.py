import json
import math
import os
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path

import ee
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse
from geoalchemy2 import Geography
from geoalchemy2.shape import to_shape
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.capacity_model import CapacityFactorModel
from app.database import SessionLocal, engine, get_db
from app.emissions import (
    EMISSION_FACTORS_KG_PER_MWH,
    FOREST_SEQUESTRATION_TONNES_CO2_PER_HECTARE_YEAR,
    estimate_annual_co2_tonnes,
    estimate_datacenter_impact,
    estimate_forest_hectares_to_offset,
    estimate_grid_average_emission_factor_kg_per_mwh,
)
from app.export import export_to_csv, export_to_geojson
from app.models import County
from app.models import PowerPlant as LocationModel
from app.tree_cover import estimate_illinois_tree_cover_hectares

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
GENERATION_YEARS = ["2013", "2014", "2015", "2016", "2017", "2018", "2019"]
EXPORT_FIELDS = {
    "id",
    "name",
    "primary_fuel",
    "capacity_mw",
    "lat",
    "lon",
    *(f"generation_{year}" for year in GENERATION_YEARS),
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    if engine is None:
        raise RuntimeError(
            "DATABASE_URL is required when running Uvicorn directly. "
            "For production, start the app with Docker Compose."
        )

    # Train the capacity-factor model once, at startup, on whichever
    # plants have real 2019 generation data right now — cheap enough
    # (a few hundred rows) that there's no need to persist it to disk.
    db = SessionLocal()
    try:
        rows = (
            db.query(
                LocationModel.capacity_mw,
                LocationModel.primary_fuel,
                LocationModel.generation_gwh_2019,
            )
            .filter(LocationModel.generation_gwh_2019.isnot(None))
            .all()
        )
    finally:
        db.close()

    model = CapacityFactorModel()
    model.fit(list(rows))
    app.state.capacity_model = model

    # Also computed once at startup (an Earth Engine query over the whole
    # state takes ~20s). Not every clone of this repo has Earth Engine
    # credentials set up yet, so a failure here shouldn't crash the rest
    # of the app — /api/carbon-sink just reports it's unavailable.
    app.state.tree_cover_hectares = None
    gee_project_id = os.environ.get("GEE_PROJECT_ID")
    if gee_project_id:
        try:
            ee.Initialize(project=gee_project_id)
            app.state.tree_cover_hectares = estimate_illinois_tree_cover_hectares()
        except Exception as error:  # noqa: BLE001 - many unrelated external
            # failures (expired auth, network, EE quota) should all degrade
            # the same way: app keeps starting, endpoint reports unavailable.
            print(f"Earth Engine tree-cover estimate unavailable: {error}")

    yield


docs_enabled = os.environ.get("ENABLE_API_DOCS", "false").lower() == "true"
app = FastAPI(
    title="CyberGIS Dashboard API",
    lifespan=lifespan,
    docs_url="/docs" if docs_enabled else None,
    redoc_url="/redoc" if docs_enabled else None,
    openapi_url="/openapi.json" if docs_enabled else None,
)
allowed_hosts = [
    host.strip()
    for host in os.environ.get(
        "ALLOWED_HOSTS", "localhost,127.0.0.1,testserver"
    ).split(",")
    if host.strip()
]
app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = (
        "camera=(), microphone=(), payment=(), usb=()"
    )
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' https://unpkg.com; "
        "style-src 'self' 'unsafe-inline' https://unpkg.com "
        "https://fonts.googleapis.com; "
        "font-src https://fonts.gstatic.com; "
        "img-src 'self' data: https:; "
        "connect-src 'self'; object-src 'none'; base-uri 'self'; "
        "frame-ancestors 'none'; form-action 'self'"
    )
    if os.environ.get("ENABLE_HSTS", "false").lower() == "true":
        response.headers["Strict-Transport-Security"] = (
            "max-age=31536000; includeSubDomains"
        )
    return response


def generation_by_year(row: LocationModel) -> dict[str, float | None]:
    return {year: getattr(row, f"generation_gwh_{year}") for year in GENERATION_YEARS}


def build_location(
    row: LocationModel, capacity_model: CapacityFactorModel
) -> "Location":
    point = to_shape(row.geom)
    predicted_capacity_factor = None
    if row.generation_gwh_2019 is None:
        predicted_capacity_factor = capacity_model.predict(
            row.primary_fuel, row.capacity_mw
        )
    co2, source = estimate_annual_co2_tonnes(
        row.capacity_mw,
        row.primary_fuel,
        row.generation_gwh_2019,
        predicted_capacity_factor,
    )

    # Calculate efficiency and CO2 intensity
    efficiency_gwh_per_mw = None
    co2_intensity_tonnes_per_gwh = None
    if row.generation_gwh_2019 is not None and row.generation_gwh_2019 > 0:
        efficiency_gwh_per_mw = row.generation_gwh_2019 / row.capacity_mw
        co2_intensity_tonnes_per_gwh = co2 / row.generation_gwh_2019

    # Calculate CO2 if plant were replaced with solar, using the same
    # emissions-scaling logic as the transition endpoint.
    fuel_emi = EMISSION_FACTORS_KG_PER_MWH.get(
        row.primary_fuel, EMISSION_FACTORS_KG_PER_MWH["Other"]
    )
    solar_co2 = (
        co2 * (EMISSION_FACTORS_KG_PER_MWH["Solar"] / fuel_emi) if fuel_emi > 0 else co2
    )

    return Location(
        id=row.id,
        name=row.name,
        capacity_mw=row.capacity_mw,
        primary_fuel=row.primary_fuel,
        owner=row.owner,
        lon=point.x,
        lat=point.y,
        estimated_co2_tonnes_per_year=co2,
        data_source=source,
        generation_by_year=generation_by_year(row),
        efficiency_gwh_per_mw=efficiency_gwh_per_mw,
        co2_intensity_tonnes_per_gwh=co2_intensity_tonnes_per_gwh,
        solar_co2_if_replaced_tonnes_per_year=solar_co2,
    )


class Location(BaseModel):
    id: int
    name: str
    capacity_mw: float
    primary_fuel: str
    owner: str | None
    lat: float
    lon: float
    estimated_co2_tonnes_per_year: float
    data_source: str
    generation_by_year: dict[str, float | None]
    efficiency_gwh_per_mw: float | None
    co2_intensity_tonnes_per_gwh: float | None
    solar_co2_if_replaced_tonnes_per_year: float


class PlantDetail(BaseModel):
    id: int
    name: str
    primary_fuel: str
    owner: str | None
    capacity_mw: float
    lat: float
    lon: float
    estimated_co2_tonnes_per_year: float
    data_source: str
    generation_by_year: dict[str, float | None]
    predicted_capacity_factor: float | None
    efficiency_gwh_per_mw: float | None
    co2_intensity_tonnes_per_gwh: float | None


class FuelCapacity(BaseModel):
    fuel: str
    capacity_mw: float


class Stats(BaseModel):
    total_plants: int
    total_capacity_mw: float
    by_fuel: list[FuelCapacity]
    total_estimated_co2_tonnes_per_year: float
    total_forest_hectares_to_offset: float


class DatacenterImpact(BaseModel):
    mw: float
    annual_energy_mwh: float
    estimated_co2_tonnes_per_year: float
    forest_hectares_to_offset: float
    grid_emission_factor_kg_per_mwh: float


class CarbonSink(BaseModel):
    tree_cover_hectares: float
    estimated_co2_sequestered_tonnes_per_year: float


class ScenarioResult(BaseModel):
    name: str
    total_co2_tonnes: float
    total_plants: int
    total_capacity_mw: float


class Comparison(BaseModel):
    scenario1: ScenarioResult
    scenario2: ScenarioResult


class CountyStats(BaseModel):
    geoid: str
    name: str
    plants: int
    capacity_mw: float
    estimated_co2_tonnes_per_year: float


class CountiesList(BaseModel):
    counties: list[CountyStats]


@app.get("/")
def read_intro():
    return FileResponse(STATIC_DIR / "intro.html")


@app.get("/api/health")
def read_health():
    return {"status": "ok", "service": "cybergis-dashboard"}


@app.get("/api/locations")
def read_locations(db: Session = Depends(get_db)) -> list[Location]:
    rows = db.query(LocationModel).all()
    return [build_location(row, app.state.capacity_model) for row in rows]


class Rankings(BaseModel):
    top_emitters: list[Location]
    most_carbon_intensive: list[Location]
    most_efficient: list[Location]
    least_efficient: list[Location]


@app.get("/api/rankings")
def read_rankings(limit: int = 10, db: Session = Depends(get_db)) -> Rankings:
    if not 1 <= limit <= 50:
        raise HTTPException(status_code=400, detail="limit must be between 1 and 50")
    rows = db.query(LocationModel).all()
    plants = [build_location(row, app.state.capacity_model) for row in rows]
    # Efficiency and intensity are only defined for plants with real 2019 generation.
    measured = [p for p in plants if p.efficiency_gwh_per_mw is not None]
    return Rankings(
        top_emitters=sorted(
            plants, key=lambda p: p.estimated_co2_tonnes_per_year, reverse=True
        )[:limit],
        most_carbon_intensive=sorted(
            measured,
            key=lambda p: (-p.co2_intensity_tonnes_per_gwh, -p.capacity_mw),
        )[:limit],
        most_efficient=sorted(
            measured, key=lambda p: p.efficiency_gwh_per_mw, reverse=True
        )[:limit],
        least_efficient=sorted(measured, key=lambda p: p.efficiency_gwh_per_mw)[:limit],
    )


class OwnerStats(BaseModel):
    owner: str | None
    total_capacity_mw: float
    total_emissions_tonnes_per_year: float
    plant_count: int


class OwnersList(BaseModel):
    owners: list[OwnerStats]


@app.get("/api/owners")
def read_owners(db: Session = Depends(get_db)) -> OwnersList:
    """Aggregate plant statistics by owner/operator."""
    rows = db.query(LocationModel).all()
    plants = [build_location(row, app.state.capacity_model) for row in rows]

    # Group by owner
    owner_stats: dict[str | None, dict] = {}
    for plant in plants:
        owner = plant.owner or "Unknown"
        if owner not in owner_stats:
            owner_stats[owner] = {
                "capacity_mw": 0.0,
                "emissions_tonnes_per_year": 0.0,
                "count": 0,
            }
        owner_stats[owner]["capacity_mw"] += plant.capacity_mw
        owner_stats[owner]["emissions_tonnes_per_year"] += (
            plant.estimated_co2_tonnes_per_year
        )
        owner_stats[owner]["count"] += 1

    # Convert to response model, sorted by emissions descending
    owners_list = [
        OwnerStats(
            owner=owner if owner != "Unknown" else None,
            total_capacity_mw=stats["capacity_mw"],
            total_emissions_tonnes_per_year=stats["emissions_tonnes_per_year"],
            plant_count=stats["count"],
        )
        for owner, stats in owner_stats.items()
    ]
    owners_list.sort(key=lambda o: o.total_emissions_tonnes_per_year, reverse=True)

    return OwnersList(owners=owners_list)


class OwnerYearlyEmissions(BaseModel):
    year: int
    total_emissions_tonnes: float


class OwnerTrends(BaseModel):
    owner: str | None
    years: list[OwnerYearlyEmissions]


@app.get("/api/owner-trends")
def read_owner_trends(
    owner: str = Query(min_length=1, max_length=200),
    db: Session = Depends(get_db),
) -> OwnerTrends:
    """Get yearly emissions trend (2013-2019) for a specific owner."""
    rows = db.query(LocationModel).all()
    plants = [build_location(row, app.state.capacity_model) for row in rows]

    # Filter to only this owner
    owner_plants = [
        p
        for p in plants
        if (p.owner or "Unknown") == owner or (owner == "Unknown" and not p.owner)
    ]

    if not owner_plants:
        raise HTTPException(status_code=404, detail=f"Owner not found: {owner}")

    # Calculate emissions by year
    yearly_emissions = []
    for year in GENERATION_YEARS:
        year_int = int(year)
        total_co2 = 0.0

        for plant in owner_plants:
            gen_gwh = plant.generation_by_year.get(year)
            if gen_gwh is not None:
                # Clamp negative generation to 0
                gen_gwh = max(0, gen_gwh)
                emi = EMISSION_FACTORS_KG_PER_MWH.get(
                    plant.primary_fuel, EMISSION_FACTORS_KG_PER_MWH["Other"]
                )
                co2_tonnes = gen_gwh * 1000 * emi / 1000
                total_co2 += co2_tonnes

        yearly_emissions.append(
            OwnerYearlyEmissions(year=year_int, total_emissions_tonnes=total_co2)
        )

    return OwnerTrends(owner=owner, years=yearly_emissions)


class TransitionPoint(BaseModel):
    year: int
    baseline_co2_tonnes: float
    scenario_co2_tonnes: float


class Transition(BaseModel):
    fuel: str
    start_year: int
    target_year: int
    baseline_co2_tonnes: float
    fuel_co2_tonnes: float
    fully_transitioned_co2_tonnes: float
    points: list[TransitionPoint]


REPLACEMENT_FUEL = "Solar"
MAX_TRANSITION_YEARS = 30


@app.get("/api/transition")
def read_transition(
    fuel: str, target_year: int, db: Session = Depends(get_db)
) -> Transition:
    """Statewide CO2 if every plant of one fuel is replaced by solar, phased in linearly."""
    start_year = date.today().year
    if not start_year < target_year <= start_year + MAX_TRANSITION_YEARS:
        raise HTTPException(
            status_code=400,
            detail=f"target_year must be between {start_year + 1} and {start_year + MAX_TRANSITION_YEARS}",
        )
    if fuel not in EMISSION_FACTORS_KG_PER_MWH:
        raise HTTPException(status_code=400, detail=f"Unknown fuel: {fuel}")

    rows = db.query(LocationModel).all()
    plants = [build_location(row, app.state.capacity_model) for row in rows]
    baseline = sum(p.estimated_co2_tonnes_per_year for p in plants)
    fuel_co2 = sum(
        p.estimated_co2_tonnes_per_year for p in plants if p.primary_fuel == fuel
    )
    # Same electricity, produced by solar instead: emissions scale by the
    # ratio of the two lifecycle emission factors.
    replaced_co2 = fuel_co2 * (
        EMISSION_FACTORS_KG_PER_MWH[REPLACEMENT_FUEL]
        / EMISSION_FACTORS_KG_PER_MWH[fuel]
        if EMISSION_FACTORS_KG_PER_MWH[fuel] > 0
        else 1
    )
    fully_transitioned = baseline - fuel_co2 + replaced_co2

    span = target_year - start_year
    points = [
        TransitionPoint(
            year=year,
            baseline_co2_tonnes=baseline,
            scenario_co2_tonnes=baseline
            - (baseline - fully_transitioned) * (year - start_year) / span,
        )
        for year in range(start_year, target_year + 1)
    ]
    return Transition(
        fuel=fuel,
        start_year=start_year,
        target_year=target_year,
        baseline_co2_tonnes=baseline,
        fuel_co2_tonnes=fuel_co2,
        fully_transitioned_co2_tonnes=fully_transitioned,
        points=points,
    )


class SimilarPlants(BaseModel):
    plant_id: int
    fuel: str
    similar: list[Location]


def similarity_distance(
    target: Location, other: Location, capacity_range: float, efficiency_range: float
) -> float:
    """Smaller is more alike: scaled capacity gap plus, if both known, scaled efficiency gap."""
    distance = abs(math.log(target.capacity_mw) - math.log(other.capacity_mw))
    distance /= capacity_range
    if (
        target.efficiency_gwh_per_mw is not None
        and other.efficiency_gwh_per_mw is not None
    ):
        distance += (
            abs(target.efficiency_gwh_per_mw - other.efficiency_gwh_per_mw)
            / efficiency_range
        )
    return distance


@app.get("/api/plant/{plant_id}/similar")
def read_similar_plants(
    plant_id: int, limit: int = 5, db: Session = Depends(get_db)
) -> SimilarPlants:
    """Plants with the same fuel and the closest capacity and efficiency."""
    if not 1 <= limit <= 20:
        raise HTTPException(status_code=400, detail="limit must be between 1 and 20")
    target_row = db.query(LocationModel).filter(LocationModel.id == plant_id).first()
    if not target_row:
        raise HTTPException(status_code=404, detail="Plant not found")

    rows = (
        db.query(LocationModel)
        .filter(LocationModel.primary_fuel == target_row.primary_fuel)
        .all()
    )
    group = [build_location(row, app.state.capacity_model) for row in rows]
    target = next(p for p in group if p.id == plant_id)
    others = [p for p in group if p.id != plant_id]

    log_capacities = [math.log(p.capacity_mw) for p in group]
    efficiencies = [
        p.efficiency_gwh_per_mw for p in group if p.efficiency_gwh_per_mw is not None
    ]
    capacity_range = (max(log_capacities) - min(log_capacities)) or 1.0
    efficiency_range = (max(efficiencies) - min(efficiencies)) if efficiencies else 1.0
    efficiency_range = efficiency_range or 1.0

    others.sort(
        key=lambda p: similarity_distance(target, p, capacity_range, efficiency_range)
    )
    return SimilarPlants(
        plant_id=plant_id, fuel=target.primary_fuel, similar=others[:limit]
    )


@app.get("/map")
def read_map():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/stats")
def read_stats(db: Session = Depends(get_db)) -> Stats:
    total_plants = db.query(func.count(LocationModel.id)).scalar()
    total_capacity_mw = db.query(func.sum(LocationModel.capacity_mw)).scalar() or 0.0

    by_fuel_rows = (
        db.query(LocationModel.primary_fuel, func.sum(LocationModel.capacity_mw))
        .group_by(LocationModel.primary_fuel)
        .order_by(func.sum(LocationModel.capacity_mw).desc())
        .all()
    )
    by_fuel = [
        FuelCapacity(fuel=fuel, capacity_mw=capacity_mw)
        for fuel, capacity_mw in by_fuel_rows
    ]
    all_plants = db.query(LocationModel).all()
    total_co2 = 0
    for plant in all_plants:
        predicted_capacity_factor = None
        if plant.generation_gwh_2019 is None:
            predicted_capacity_factor = app.state.capacity_model.predict(
                plant.primary_fuel, plant.capacity_mw
            )
        co2, _ = estimate_annual_co2_tonnes(
            plant.capacity_mw,
            plant.primary_fuel,
            plant.generation_gwh_2019,
            predicted_capacity_factor,
        )
        total_co2 += co2

    return Stats(
        total_plants=total_plants,
        total_capacity_mw=total_capacity_mw,
        by_fuel=by_fuel,
        total_estimated_co2_tonnes_per_year=total_co2,
        total_forest_hectares_to_offset=estimate_forest_hectares_to_offset(total_co2),
    )


class YearlyTrend(BaseModel):
    year: int
    capacity_mw: float
    generation_gwh: float
    estimated_co2_tonnes_per_year: float


class FuelYearlyBreakdown(BaseModel):
    year: int
    fuel: str
    capacity_mw: float
    generation_gwh: float


class HistoricalTrends(BaseModel):
    capacity_trend: list[YearlyTrend]
    emissions_trend: list[YearlyTrend]
    fuel_mix_trend: list[FuelYearlyBreakdown]


@app.get("/api/historical-trends")
def read_historical_trends(db: Session = Depends(get_db)) -> HistoricalTrends:
    """Get historical trends for capacity, emissions, and fuel mix over 2013-2019."""
    all_plants = db.query(LocationModel).all()

    capacity_trend = []
    emissions_trend = []
    fuel_mix_trend = []

    total_capacity = db.query(func.sum(LocationModel.capacity_mw)).scalar() or 0.0

    for year in GENERATION_YEARS:
        year_int = int(year)

        # Get generation column name for this year
        gen_column_name = f"generation_gwh_{year}"

        # Calculate total CO2 for this year
        total_co2_year = 0
        total_generation_year = 0.0
        for plant in all_plants:
            gen_gwh = getattr(plant, gen_column_name, None)
            total_generation_year += gen_gwh or 0.0
            co2, _ = estimate_annual_co2_tonnes(
                plant.capacity_mw,
                plant.primary_fuel,
                gen_gwh,
                None,
            )
            total_co2_year += co2

        capacity_trend.append(
            YearlyTrend(
                year=year_int,
                capacity_mw=total_capacity,
                generation_gwh=total_generation_year,
                estimated_co2_tonnes_per_year=total_co2_year,
            )
        )

        emissions_trend.append(
            YearlyTrend(
                year=year_int,
                capacity_mw=total_capacity,
                generation_gwh=total_generation_year,
                estimated_co2_tonnes_per_year=total_co2_year,
            )
        )

        # Fuel mix for this year: capacity is today's (no history on file),
        # generation is the measured value for this year. Negative generation
        # (storage charging) is counted as zero so shares stay between 0 and 1.
        fuel_capacity: dict[str, float] = {}
        fuel_generation: dict[str, float] = {}
        for plant in all_plants:
            fuel = plant.primary_fuel
            fuel_capacity[fuel] = fuel_capacity.get(fuel, 0.0) + plant.capacity_mw
            gen_gwh = getattr(plant, gen_column_name, None) or 0.0
            fuel_generation[fuel] = fuel_generation.get(fuel, 0.0) + max(gen_gwh, 0.0)

        for fuel, capacity in fuel_capacity.items():
            fuel_mix_trend.append(
                FuelYearlyBreakdown(
                    year=year_int,
                    fuel=fuel,
                    capacity_mw=capacity,
                    generation_gwh=fuel_generation[fuel],
                )
            )

    return HistoricalTrends(
        capacity_trend=capacity_trend,
        emissions_trend=emissions_trend,
        fuel_mix_trend=fuel_mix_trend,
    )


@app.get("/api/counties")
def read_counties(db: Session = Depends(get_db)) -> CountiesList:
    """Get Illinois counties with aggregated power plant emissions."""
    counties = db.query(County).order_by(County.name).all()

    county_stats = []
    for county in counties:
        plants = (
            db.query(LocationModel)
            .filter(func.ST_Contains(county.geom, LocationModel.geom))
            .all()
        )

        total_capacity = 0.0
        total_co2 = 0.0
        for plant in plants:
            total_capacity += plant.capacity_mw
            predicted_cf = None
            if plant.generation_gwh_2019 is None:
                predicted_cf = app.state.capacity_model.predict(
                    plant.primary_fuel, plant.capacity_mw
                )
            co2, _ = estimate_annual_co2_tonnes(
                plant.capacity_mw,
                plant.primary_fuel,
                plant.generation_gwh_2019,
                predicted_cf,
            )
            total_co2 += co2

        county_stats.append(
            CountyStats(
                geoid=county.geoid,
                name=county.name,
                plants=len(plants),
                capacity_mw=total_capacity,
                estimated_co2_tonnes_per_year=total_co2,
            )
        )

    return CountiesList(counties=county_stats)


@app.get("/api/counties/geojson")
def read_counties_geojson(db: Session = Depends(get_db)):
    """Get Illinois counties as GeoJSON with aggregated stats for map visualization."""
    county_rows = db.query(County).order_by(County.name).all()

    features = []
    for county in county_rows:
        plants = (
            db.query(LocationModel)
            .filter(func.ST_Contains(county.geom, LocationModel.geom))
            .all()
        )

        total_capacity = 0.0
        total_co2 = 0.0
        for plant in plants:
            total_capacity += plant.capacity_mw
            predicted_cf = None
            if plant.generation_gwh_2019 is None:
                predicted_cf = app.state.capacity_model.predict(
                    plant.primary_fuel, plant.capacity_mw
                )
            co2, _ = estimate_annual_co2_tonnes(
                plant.capacity_mw,
                plant.primary_fuel,
                plant.generation_gwh_2019,
                predicted_cf,
            )
            total_co2 += co2

        geom_geojson = db.query(func.ST_AsGeoJSON(county.geom)).scalar()
        geom = json.loads(geom_geojson)

        feature = {
            "type": "Feature",
            "geometry": geom,
            "properties": {
                "geoid": county.geoid,
                "name": county.name,
                "plants": len(plants),
                "capacity_mw": round(total_capacity, 2),
                "estimated_co2_tonnes_per_year": round(total_co2, 2),
                "co2_per_mw": round(total_co2 / total_capacity, 2)
                if total_capacity > 0
                else 0,
            },
        }
        features.append(feature)

    return {
        "type": "FeatureCollection",
        "features": features,
    }


@app.get("/api/datacenter-impact")
def read_datacenter_impact(
    mw: float, db: Session = Depends(get_db)
) -> DatacenterImpact:
    if mw <= 0 or mw > 10000:
        raise HTTPException(
            status_code=400, detail="mw must be a positive number up to 10000"
        )

    plants = db.query(
        LocationModel.capacity_mw,
        LocationModel.primary_fuel,
        LocationModel.generation_gwh_2019,
    ).all()
    grid_factor = estimate_grid_average_emission_factor_kg_per_mwh(plants)
    annual_energy_mwh, co2_tonnes, forest_hectares = estimate_datacenter_impact(
        mw, grid_factor
    )

    return DatacenterImpact(
        mw=mw,
        annual_energy_mwh=annual_energy_mwh,
        estimated_co2_tonnes_per_year=co2_tonnes,
        forest_hectares_to_offset=forest_hectares,
        grid_emission_factor_kg_per_mwh=grid_factor,
    )


@app.get("/api/carbon-sink")
def read_carbon_sink() -> CarbonSink:
    tree_cover_hectares = app.state.tree_cover_hectares
    if tree_cover_hectares is None:
        raise HTTPException(
            status_code=503,
            detail="Tree-cover data is unavailable (Earth Engine not configured).",
        )

    sequestered_co2_tonnes = (
        tree_cover_hectares * FOREST_SEQUESTRATION_TONNES_CO2_PER_HECTARE_YEAR
    )
    return CarbonSink(
        tree_cover_hectares=tree_cover_hectares,
        estimated_co2_sequestered_tonnes_per_year=sequestered_co2_tonnes,
    )


def calculate_scenario_co2(
    scenario: str, plants: list[LocationModel], capacity_model: CapacityFactorModel
) -> tuple[float, str]:
    """Calculate total CO2 for a scenario.
    scenario = "actual" → use real data
    scenario = "fuel:Solar" → assume all plants run on Solar
    Returns (total_co2_tonnes, display_name)
    """
    if scenario == "actual":
        total_co2 = 0
        for plant in plants:
            predicted_capacity_factor = None
            if plant.generation_gwh_2019 is None:
                predicted_capacity_factor = capacity_model.predict(
                    plant.primary_fuel, plant.capacity_mw
                )
            co2, _ = estimate_annual_co2_tonnes(
                plant.capacity_mw,
                plant.primary_fuel,
                plant.generation_gwh_2019,
                predicted_capacity_factor,
            )
            total_co2 += co2
        return total_co2, "Actual (2019)"
    elif scenario.startswith("fuel:"):
        fuel = scenario.replace("fuel:", "")
        total_co2 = 0
        for plant in plants:
            co2, _ = estimate_annual_co2_tonnes(
                plant.capacity_mw, fuel, generation_gwh_2019=None
            )
            total_co2 += co2
        return total_co2, f"All {fuel}"
    else:
        raise HTTPException(status_code=400, detail="Invalid scenario")


@app.get("/compare")
def read_compare():
    return FileResponse(STATIC_DIR / "compare.html")


@app.get("/api/compare")
def compare_scenarios(
    scenario1: str = "actual",
    scenario2: str = "fuel:Solar",
    db: Session = Depends(get_db),
) -> Comparison:
    plants = db.query(LocationModel).all()
    total_plants = len(plants)
    total_capacity_mw = sum(p.capacity_mw for p in plants)

    co2_1, name_1 = calculate_scenario_co2(scenario1, plants, app.state.capacity_model)
    co2_2, name_2 = calculate_scenario_co2(scenario2, plants, app.state.capacity_model)

    return Comparison(
        scenario1=ScenarioResult(
            name=name_1,
            total_co2_tonnes=co2_1,
            total_plants=total_plants,
            total_capacity_mw=total_capacity_mw,
        ),
        scenario2=ScenarioResult(
            name=name_2,
            total_co2_tonnes=co2_2,
            total_plants=total_plants,
            total_capacity_mw=total_capacity_mw,
        ),
    )


@app.get("/dashboard")
def read_dashboard():
    return FileResponse(STATIC_DIR / "dashboard.html")


@app.get("/performance")
def read_performance():
    return FileResponse(STATIC_DIR / "performance.html")


@app.get("/api/plants/{fuel}")
def read_plants_by_fuel(fuel: str, db: Session = Depends(get_db)) -> list[Location]:
    rows = db.query(LocationModel).filter(LocationModel.primary_fuel == fuel).all()
    return [build_location(row, app.state.capacity_model) for row in rows]


@app.get("/api/locations/nearby")
def read_nearby_locations(
    lat: float, lon: float, radius_km: float, db: Session = Depends(get_db)
) -> list[Location]:
    if not -90 <= lat <= 90:
        raise HTTPException(
            status_code=400, detail="latitude must be between -90 and 90"
        )
    if not -180 <= lon <= 180:
        raise HTTPException(
            status_code=400, detail="longitude must be between -180 and 180"
        )
    if radius_km <= 0 or radius_km > 1000:
        raise HTTPException(
            status_code=400, detail="radius_km must be between 0 and 1000"
        )
    rows = (
        db.query(LocationModel)
        .filter(
            func.ST_DWithin(
                func.cast(LocationModel.geom, Geography),
                func.cast(
                    func.ST_SetSRID(func.ST_MakePoint(lon, lat), 4326), Geography
                ),
                radius_km * 1000,
            )
        )
        .all()
    )
    return [build_location(row, app.state.capacity_model) for row in rows]


@app.get("/plant/{plant_id}")
def read_plant_detail(plant_id: int):
    return FileResponse(STATIC_DIR / "plant-detail.html")


@app.get("/api/plant/{plant_id}")
def read_plant_detail_api(plant_id: int, db: Session = Depends(get_db)) -> PlantDetail:
    plant = db.query(LocationModel).filter(LocationModel.id == plant_id).first()
    if not plant:
        raise HTTPException(status_code=404, detail="Plant not found")

    point = to_shape(plant.geom)
    predicted_capacity_factor = None
    if plant.generation_gwh_2019 is None:
        predicted_capacity_factor = app.state.capacity_model.predict(
            plant.primary_fuel, plant.capacity_mw
        )
    co2, source = estimate_annual_co2_tonnes(
        plant.capacity_mw,
        plant.primary_fuel,
        plant.generation_gwh_2019,
        predicted_capacity_factor,
    )

    # Calculate efficiency and CO2 intensity
    efficiency_gwh_per_mw = None
    co2_intensity_tonnes_per_gwh = None
    if plant.generation_gwh_2019 is not None and plant.generation_gwh_2019 > 0:
        efficiency_gwh_per_mw = plant.generation_gwh_2019 / plant.capacity_mw
        co2_intensity_tonnes_per_gwh = co2 / plant.generation_gwh_2019

    return PlantDetail(
        id=plant.id,
        name=plant.name,
        primary_fuel=plant.primary_fuel,
        owner=plant.owner,
        capacity_mw=plant.capacity_mw,
        lat=point.x,
        lon=point.y,
        estimated_co2_tonnes_per_year=co2,
        data_source=source,
        generation_by_year=generation_by_year(plant),
        predicted_capacity_factor=predicted_capacity_factor,
        efficiency_gwh_per_mw=efficiency_gwh_per_mw,
        co2_intensity_tonnes_per_gwh=co2_intensity_tonnes_per_gwh,
    )


@app.get("/export")
def read_export():
    return FileResponse(STATIC_DIR / "export.html")


@app.get("/api/export")
def export_plants(
    format: str = "csv",
    fuel: str | None = None,
    fields: str = "id,name,primary_fuel,capacity_mw,lat,lon,generation_2019",
    db: Session = Depends(get_db),
):
    """Export plants to CSV or GeoJSON.
    Query params:
    - format: 'csv' or 'geojson'
    - fuel: optional fuel type filter (e.g. 'Solar')
    - fields: comma-separated list of field names to include
    """
    if format not in ("csv", "geojson"):
        raise HTTPException(status_code=400, detail="format must be 'csv' or 'geojson'")

    field_list = [f.strip() for f in fields.split(",")]
    if not field_list or len(field_list) > len(EXPORT_FIELDS):
        raise HTTPException(status_code=400, detail="invalid export fields")
    invalid_fields = sorted(set(field_list) - EXPORT_FIELDS)
    if invalid_fields:
        raise HTTPException(
            status_code=400,
            detail=f"unknown export fields: {', '.join(invalid_fields)}",
        )
    if fuel is not None and fuel not in EMISSION_FACTORS_KG_PER_MWH:
        raise HTTPException(status_code=400, detail="unknown fuel")

    query = db.query(LocationModel)

    if fuel:
        query = query.filter(LocationModel.primary_fuel == fuel)

    plants = query.all()

    if format == "csv":
        content = export_to_csv(plants, field_list)
        filename = (
            f"power-plants-{fuel or 'all'}.csv" if fuel else "power-plants-all.csv"
        )
        return {
            "content": content,
            "filename": filename,
            "format": "csv",
        }
    else:
        content = export_to_geojson(plants, field_list)
        filename = f"power-plants-{fuel or 'all'}.geojson"
        return {
            "content": content,
            "filename": filename,
            "format": "geojson",
        }
