from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import User, Role, Geofence
from app.schemas import AircraftListResponse
from app.services.opensky_service import fetch_live_airplanes
from app.services.rule_engine import evaluate_airspace_violations
from app.services.alert_engine import process_alerts

router = APIRouter(
    prefix="/airplanes",
    tags=["Airplanes"]
)

MOCK_TEST_PLANES = [
    {
        "icao24": "test01",
        "callsign": "TEST-INC1",
        "longitude": 35.4150,
        "latitude": 37.0040,
        "altitude": 3500.0,
        "velocity": 210.0,
        "heading": 90.0,
    },
    {
        "icao24": "test02",
        "callsign": "TEST-ESB1",
        "longitude": 32.9960,
        "latitude": 40.1200,
        "altitude": 2200.0,
        "velocity": 140.0,
        "heading": 180.0,
    },
    {
        "icao24": "test03",
        "callsign": "TEST-HIGH",
        "longitude": 35.4160,
        "latitude": 37.0050,
        "altitude": 2500.0,
        "velocity": 250.0,
        "heading": 270.0,
    },
    {
        "icao24": "test04",
        "callsign": "TEST-RISK",
        "longitude": 33.0480,
        "latitude": 40.1368,
        "altitude": 2200.0,
        "velocity": 180.0,
        "heading": 90.0,
    }
]


@router.get("/live", response_model=AircraftListResponse)
async def get_live_airplanes_route(
    mock: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    try:
        airplanes = await fetch_live_airplanes()
        if not isinstance(airplanes, list):
            airplanes = airplanes.get("airplanes", [])

        if mock:
            airplanes = list(airplanes) + MOCK_TEST_PLANES

        role = db.query(Role).filter(Role.id == current_user.role_id).first()
        user_level = role.hierarcy_level if role else 1

        active_geofences = (
            db.query(Geofence)
            .filter(
                Geofence.is_active == True,
                Geofence.required_clearance_level <= user_level
            )
            .all()
        )

        evaluated_airplanes = evaluate_airspace_violations(airplanes, active_geofences)
        process_alerts(evaluated_airplanes, db) #alert session arka planda otomatik güncellenir(istek atıldıkça)


        return {
            "total": len(evaluated_airplanes),
            "airplanes": evaluated_airplanes
        }
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Uçak verileri çekilirken bir hata oluştu: {str(e)}"
        )