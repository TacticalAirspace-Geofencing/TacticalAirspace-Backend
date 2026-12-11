from typing import List, Dict, Any
from shapely.geometry import Point
from geoalchemy2.shape import to_shape
from app.models import Geofence


def get_severity_level(clearance_level: int) -> str:
    if clearance_level >= 3:
        return "CRITICAL"
    if clearance_level == 2:
        return "HIGH"
    if clearance_level == 1:
        return "MEDIUM"
    return "WARNING"


def evaluate_airspace_violations(airplanes: List[Dict[str, Any]], geofences: List[Geofence], buffer_distance: float = 0.05) -> List[Dict[str, Any]]:
    #convert PostGIS values to python polygone for performance.
    parsed_zones =[]
    for gf in geofences:
        poly = to_shape(gf.geom)
        parsed_zones.append({"model": gf, "polygon": poly, "buffer_polygon": poly.buffer(buffer_distance)})
    evaluated_airplanes = []

    for plane in airplanes:
        plane_point = Point(plane["longitude"], plane["latitude"])
        plane_alt = plane["altitude"]

        matched_zone = None
        risk_zone = None

        for zone in parsed_zones:
            gf = zone["model"]
            polygon = zone["polygon"]

            # 1.Horizontal boundary control + 2.Vertical altitude control
            if polygon.contains(plane_point) and (gf.min_altitude <= plane_alt <= gf.max_altitude):
                #If the aircraft is violating two overlapping zones, choose the zone with the highest level of clearance_level.
                if matched_zone is None or gf.required_clearance_level > matched_zone.required_clearance_level:
                    matched_zone = gf
            elif zone["buffer_polygon"].contains(plane_point) and (gf.min_altitude <= plane_alt <= gf.max_altitude):
                if risk_zone is None or gf.required_clearance_level > risk_zone.required_clearance_level:
                    risk_zone = gf

        enriched_plane = dict(plane)# dictionary of planes(OpenSky)
        if matched_zone:
            enriched_plane["status"] = "VIOLATION"
            enriched_plane["is_violating"] = True
            enriched_plane["severity"] = get_severity_level(matched_zone.required_clearance_level)
            enriched_plane["violated_zone_id"] = matched_zone.id
            enriched_plane["violated_zone_name"] = matched_zone.name
            enriched_plane["violated_zone_type"] = matched_zone.zone_type
        elif risk_zone is not None:
            enriched_plane["status"] = "RISK"
            enriched_plane["is_violating"] = False
            enriched_plane["severity"] = "WARNING"
            enriched_plane["violated_zone_id"] = None
            enriched_plane["violated_zone_name"] = risk_zone.name
            enriched_plane["violated_zone_type"] = risk_zone.zone_type

        else:
            enriched_plane["status"] = "SAFE"
            enriched_plane["is_violating"] = False
            enriched_plane["severity"] = None
            enriched_plane["violated_zone_id"] = None
            enriched_plane["violated_zone_name"] = None
            enriched_plane["violated_zone_type"] = None

        evaluated_airplanes.append(enriched_plane)

    return evaluated_airplanes