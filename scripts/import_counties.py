#!/usr/bin/env python3
"""Import Illinois county boundaries from GeoJSON into the database."""

import json
import sys
from pathlib import Path

from geoalchemy2 import WKTElement
from shapely.geometry import shape
from sqlalchemy.orm import Session

# Add parent to path so we can import app modules
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.database import SessionLocal
from app.models import County

COUNTIES_GEOJSON = Path(__file__).parent.parent / "data" / "counties_il.geojson"


def import_counties_from_geojson(geojson_path: Path, db: Session) -> int:
    """Import county boundaries from a GeoJSON file."""
    if not geojson_path.exists():
        raise FileNotFoundError(f"GeoJSON file not found: {geojson_path}")

    with open(geojson_path) as f:
        geojson_data = json.load(f)

    count = 0
    for feature in geojson_data["features"]:
        props = feature["properties"]
        geom_dict = feature["geometry"]

        # Convert GeoJSON geometry to WKT via shapely
        geom = shape(geom_dict)
        wkt = WKTElement(geom.wkt, srid=4326)

        county = County(
            geoid=props.get("GEOID"),
            name=props.get("NAME"),
            geom=wkt,
        )
        db.add(county)
        count += 1

    db.commit()
    return count


if __name__ == "__main__":
    db = SessionLocal()
    try:
        # Clear existing counties
        db.query(County).delete()
        db.commit()
        print("Cleared existing counties")

        # Import new ones
        count = import_counties_from_geojson(COUNTIES_GEOJSON, db)
        print(f"✅ Imported {count} Illinois counties")
    except FileNotFoundError as e:
        print(f"❌ Error: {e}")
        sys.exit(1)
    finally:
        db.close()
