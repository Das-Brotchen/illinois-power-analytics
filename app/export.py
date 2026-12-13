import csv
import io
import json
from typing import Any

from geoalchemy2.shape import to_shape

from app.models import PowerPlant as LocationModel


def sanitize_csv_cell(value: Any) -> Any:
    """Prevent spreadsheet programs from treating exported text as a formula."""
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return f"'{value}"
    return value


def build_plant_row(plant: LocationModel) -> dict[str, Any]:
    """Convert a plant row to a dict of all available fields."""
    point = to_shape(plant.geom)
    return {
        "id": plant.id,
        "name": plant.name,
        "primary_fuel": plant.primary_fuel,
        "capacity_mw": plant.capacity_mw,
        "lat": point.y,
        "lon": point.x,
        "generation_2013": plant.generation_gwh_2013,
        "generation_2014": plant.generation_gwh_2014,
        "generation_2015": plant.generation_gwh_2015,
        "generation_2016": plant.generation_gwh_2016,
        "generation_2017": plant.generation_gwh_2017,
        "generation_2018": plant.generation_gwh_2018,
        "generation_2019": plant.generation_gwh_2019,
    }


def export_to_csv(plants: list[LocationModel], fields: list[str]) -> str:
    """Export plants to CSV format."""
    output = io.StringIO()
    if not plants:
        return ""

    rows = [build_plant_row(p) for p in plants]
    writer = csv.DictWriter(output, fieldnames=fields)
    writer.writeheader()
    for row in rows:
        filtered_row = {
            k: sanitize_csv_cell(v) for k, v in row.items() if k in fields
        }
        writer.writerow(filtered_row)

    return output.getvalue()


def export_to_geojson(plants: list[LocationModel], fields: list[str]) -> str:
    """Export plants to GeoJSON format."""
    features = []
    for plant in plants:
        row = build_plant_row(plant)
        filtered_props = {
            k: v for k, v in row.items() if k in fields and k not in ["lat", "lon"]
        }

        feature = {
            "type": "Feature",
            "geometry": {
                "type": "Point",
                "coordinates": [row["lon"], row["lat"]],
            },
            "properties": filtered_props,
        }
        features.append(feature)

    geojson = {
        "type": "FeatureCollection",
        "features": features,
    }
    return json.dumps(geojson, indent=2)
