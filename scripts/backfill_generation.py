import csv
import urllib.request

from app.database import SessionLocal
from app.models import PowerPlant

URL = "https://raw.githubusercontent.com/wri/global-power-plant-database/master/output_database/global_power_plant_database.csv"


def main():
    with urllib.request.urlopen(URL) as response:
        text = response.read().decode("utf-8")

    reader = csv.DictReader(text.splitlines())
    session = SessionLocal()

    updated = 0
    for row in reader:
        generation_gwh_2019 = (
            float(row["generation_gwh_2019"]) if row["generation_gwh_2019"] else None
        )
        plant = session.query(PowerPlant).filter(PowerPlant.name == row["name"]).first()
        if plant is not None:
            plant.generation_gwh_2019 = generation_gwh_2019
            updated += 1

    session.commit()
    session.close()
    print(f"Updated {updated} plants.")


if __name__ == "__main__":
    main()
