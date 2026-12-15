import json
from pathlib import Path
from sqlalchemy.orm import Session
from shapely.geometry import shape
from geoalchemy2.shape import from_shape
from app.models import Geofence


def seed_geofences(db: Session):
    json_path = Path(__file__).resolve().parent.parent / "test_zones.json"
    if not json_path.exists():
        print("Warning: test_zones.json not found.")
        return

    with open(json_path, "r", encoding="utf-8") as file:
        zones_data = json.load(file)

    json_zone_names = {z["name"] for z in zones_data}
    added, updated = 0, 0

    for zone in zones_data:
        shapely_polygon = shape(zone["geometry"])
        geom_wkb = from_shape(shapely_polygon, srid=4326)

        existing = db.query(Geofence).filter(Geofence.name == zone["name"]).first()

        if existing:
            existing.zone_type = zone["zone_type"]
            existing.min_altitude = zone["min_altitude"]
            existing.max_altitude = zone["max_altitude"]
            existing.required_clearance_level = zone["required_clearance_level"]
            existing.is_active = True
            existing.geom = geom_wkb
            updated += 1
        else:
            db.add(Geofence(
                name=zone["name"],
                zone_type=zone["zone_type"],
                min_altitude=zone["min_altitude"],
                max_altitude=zone["max_altitude"],
                required_clearance_level=zone["required_clearance_level"],
                is_active=True,
                geom=geom_wkb
            ))
            added += 1

    # Önceki testlerden kalan eski poligonlar yeni poligonlarla çakışmasın diye pasife al
    stale_zones = db.query(Geofence).filter(~Geofence.name.in_(json_zone_names)).all()
    for old_zone in stale_zones:
        old_zone.is_active = False

    db.commit()
    print(f"Tactical airspaces synced: {added} added, {updated} updated.")