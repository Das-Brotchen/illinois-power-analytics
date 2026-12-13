"""Create and seed a fresh deployment database.

The operation is idempotent: existing county and power-plant rows are kept.
"""

from sqlalchemy import text

from app.database import Base, SessionLocal, engine
from app.models import County, PowerPlant
from scripts.import_counties import COUNTIES_GEOJSON, import_counties_from_geojson
from scripts.import_power_plants import main as import_power_plants


def main() -> None:
    if engine is None:
        raise SystemExit("DATABASE_URL is required")

    with engine.begin() as connection:
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))
    Base.metadata.create_all(bind=engine)

    db = SessionLocal()
    try:
        county_count = db.query(County).count()
        plant_count = db.query(PowerPlant).count()
        if county_count == 0:
            imported = import_counties_from_geojson(COUNTIES_GEOJSON, db)
            print(f"Imported {imported} counties.")
    finally:
        db.close()

    if plant_count == 0:
        import_power_plants()

    db = SessionLocal()
    try:
        print(
            "Database ready: "
            f"{db.query(County).count()} counties, "
            f"{db.query(PowerPlant).count()} power plants."
        )
    finally:
        db.close()


if __name__ == "__main__":
    main()
