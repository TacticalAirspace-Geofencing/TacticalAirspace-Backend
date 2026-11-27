import json
from pathlib import Path
from sqlalchemy.orm import Session
from shapely.geometry import shape
from geoalchemy2.shape import from_shape
from app.models import Geofence


def seed_geofences(db: Session):
    if db.query(Geofence).first() is not None:
        return

    json_path = Path(__file__).resolve().parent.parent / "test_zones.json"
    if not json_path.exists():
        print("Warning: test_zones.json not found.")
        return

    with open(json_path, "r", encoding="utf-8") as file:
        zones_data = json.load(file)

    #every areas converts to Json file thanks to this method.
    for zone in zones_data:
        shapely_polygon = shape(zone["geometry"])
        new_zone = Geofence(
            name=zone["name"],
            zone_type=zone["zone_type"],
            min_altitude=zone["min_altitude"],
            max_altitude=zone["max_altitude"],
            required_clearance_level=zone["required_clearance_level"],
            geom=from_shape(shapely_polygon, srid=4326)
        )
        db.add(new_zone)

    db.commit()
    print(f"{len(zones_data)} Tactical airspaces has successfully been created.")