import csv
import urllib.request

from geoalchemy2.elements import WKTElement
from sqlalchemy import text

from app.database import SessionLocal
from app.models import PowerPlant

URL = "https://raw.githubusercontent.com/wri/global-power-plant-database/master/output_database/global_power_plant_database.csv"
GENERATION_YEARS = ["2013", "2014", "2015", "2016", "2017", "2018", "2019"]

# A plant counts as in Illinois if it is inside (or within this many meters of)
# a county polygon. The small tolerance keeps lakeshore plants such as
# Winnetka, which the county outlines clip by a few meters.
ILLINOIS_TOLERANCE_METERS = 50

IS_IN_ILLINOIS = text(
    """
    SELECT EXISTS (
        SELECT 1 FROM counties c
        WHERE ST_DWithin(
            ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography,
            c.geom::geography,
            :tolerance
        )
    )
    """
)


def main():
    with urllib.request.urlopen(URL) as response:
        csv_text = response.read().decode("utf-8")

    session = SessionLocal()
    if session.execute(text("SELECT count(*) FROM counties")).scalar() == 0:
        raise SystemExit(
            "The counties table is empty. Run scripts/import_counties.py first."
        )

    reader = csv.DictReader(csv_text.splitlines())
    illinois_rows = []
    for row in reader:
        if row["country"] != "USA":
            continue
        lat = float(row["latitude"])
        lon = float(row["longitude"])
        # Cheap bounding-box check first; the county test below does the real work.
        if not (36.97 <= lat <= 42.51 and -91.51 <= lon <= -87.02):
            continue
        params = {"lat": lat, "lon": lon, "tolerance": ILLINOIS_TOLERANCE_METERS}
        if session.execute(IS_IN_ILLINOIS, params).scalar():
            illinois_rows.append(row)

    for row in illinois_rows:
        capacity_mw = float(row["capacity_mw"]) if row["capacity_mw"] else 0.0

        geom = WKTElement(f"POINT({row['longitude']} {row['latitude']})", srid=4326)
        plant = PowerPlant(
            name=row["name"],
            capacity_mw=capacity_mw,
            primary_fuel=row["primary_fuel"],
            owner=row.get("owner") or None,
            geom=geom,
        )
        for year in GENERATION_YEARS:
            key = f"generation_gwh_{year}"
            value = float(row[key]) if row[key] else None
            setattr(plant, key, value)
        session.add(plant)

    session.commit()
    session.close()

    print(f"Imported {len(illinois_rows)} power plants.")


# This script INSERTS new rows (unlike the backfill scripts, which only
# update existing ones), so importing it by accident would duplicate every
# plant in the database. Guarding it behind __main__ means it only runs
# when deliberately executed as a script, not when merely imported.
if __name__ == "__main__":
    main()
