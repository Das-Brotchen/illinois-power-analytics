import csv
import urllib.request

from app.database import SessionLocal
from app.models import PowerPlant

URL = "https://raw.githubusercontent.com/wri/global-power-plant-database/master/output_database/global_power_plant_database.csv"
YEARS = ["2013", "2014", "2015", "2016", "2017", "2018"]


def main():
    with urllib.request.urlopen(URL) as response:
        text = response.read().decode("utf-8")

    reader = csv.DictReader(text.splitlines())
    session = SessionLocal()

    updated = 0
    for row in reader:
        plant = session.query(PowerPlant).filter(PowerPlant.name == row["name"]).first()
        if plant is not None:
            for year in YEARS:
                key = f"generation_gwh_{year}"
                value = float(row[key]) if row[key] else None
                setattr(plant, key, value)
            updated += 1

    session.commit()
    session.close()
    print(f"Updated {updated} plants.")


if __name__ == "__main__":
    main()
