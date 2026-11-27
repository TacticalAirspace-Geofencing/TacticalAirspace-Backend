from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from shapely.geometry import mapping
from geoalchemy2.shape import to_shape
from app.database import get_db
from app.dependencies import get_current_user
from app.models import User, Role, Geofence
from app.schemas import GeofenceResponse

router = APIRouter(prefix="/geofences", tags=["Geofences"])

def get_user_clearance(db: Session, user: User) -> int:
    role = db.query(Role).filter(Role.id == user.role_id).first()
    if not role:
        raise HTTPException(status_code=404, detail="User not found")
    return role.hierarcy_level

def serialize_geofence(gf: Geofence) -> GeofenceResponse:
    python_polygon = to_shape(gf.geom) #to_shape take numeric datas in db and convert real python polygons.
    geojson_dict = mapping(python_polygon)
    return GeofenceResponse(
        id=gf.id,
        name=gf.name,
        zone_type=gf.zone_type,
        min_altitude=gf.min_altitude,
        max_altitude=gf.max_altitude,
        required_clearance_level=gf.required_clearance_level,
        is_active=gf.is_active,
        geometry=geojson_dict
    )

@router.get("/", response_model=List[GeofenceResponse])
def get_geofences(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    user_level = get_user_clearance(db, current_user)
    geofences = (db.query(Geofence).
                 filter(Geofence.is_active == True,
                        Geofence.required_clearance_level <= user_level).all())

    return [serialize_geofence(gf) for gf in geofences]