"""Compares LinearRegression vs. RandomForestRegressor predictions for the
Illinois power plants missing real 2019 generation data, so the author can look
at the two side by side and judge which one to actually use in the app.

Run with: uv run python scripts/compare_capacity_models.py
"""

from sklearn.ensemble import RandomForestRegressor

from app.capacity_model import CapacityFactorModel
from app.database import SessionLocal
from app.models import PowerPlant


def main():
    db = SessionLocal()
    try:
        known_plants = (
            db.query(
                PowerPlant.capacity_mw,
                PowerPlant.primary_fuel,
                PowerPlant.generation_gwh_2019,
            )
            .filter(PowerPlant.generation_gwh_2019.isnot(None))
            .all()
        )
        missing_plants = (
            db.query(PowerPlant).filter(PowerPlant.generation_gwh_2019.is_(None)).all()
        )
    finally:
        db.close()

    linear_model = CapacityFactorModel()
    linear_model.fit(list(known_plants))

    forest_model = CapacityFactorModel(
        regressor=RandomForestRegressor(n_estimators=100, random_state=42)
    )
    forest_model.fit(list(known_plants))

    print(f"Trained on {len(known_plants)} plants with real 2019 generation.\n")
    print(f"{'Plant':<35} {'Fuel':<12} {'MW':>8} {'Linear':>10} {'Forest':>10}")
    for plant in missing_plants:
        linear_prediction = linear_model.predict(plant.primary_fuel, plant.capacity_mw)
        forest_prediction = forest_model.predict(plant.primary_fuel, plant.capacity_mw)
        print(
            f"{plant.name:<35} {plant.primary_fuel:<12} {plant.capacity_mw:>8.1f} "
            f"{linear_prediction:>10.3f} {forest_prediction:>10.3f}"
        )


if __name__ == "__main__":
    main()
