import logging
from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import User, Role, Geofence
from app.schemas import AircraftListResponse
from app.services.opensky_service import fetch_live_airplanes
from app.services.rule_engine import evaluate_airspace_violations
from app.services.alert_engine import process_alerts

logger = logging.getLogger(__name__)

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
        raw_airplanes = await fetch_live_airplanes()
        if isinstance(raw_airplanes, dict):
            airplanes = raw_airplanes.get("airplanes", [])
        elif isinstance(raw_airplanes, list):
            airplanes = raw_airplanes
        else:
            airplanes = []

        if mock:
            airplanes = list(airplanes) + MOCK_TEST_PLANES

        # 1. Tüm aktif geofence'leri çek (alarm motoru yetkiden bağımsız çalışmalı)
        all_active_geofences = (
            db.query(Geofence)
            .filter(Geofence.is_active == True)
            .all()
        )

        # 2. Tüm ihlalleri hesapla ve alarmları tetikle
        evaluated_airplanes = evaluate_airspace_violations(airplanes, all_active_geofences)
        try:
            process_alerts(evaluated_airplanes, db)
        except Exception as alert_err:
            # Alert kaydı hata verirse canlı radar akışını 500 ile düşürme
            db.rollback()
            logger.error("Alert işlenirken hata oluştu: %s", alert_err)

        # 3. Kullanıcıya dönecek ihlalleri yetki seviyesine göre filtrele
        role = db.query(Role).filter(Role.id == current_user.role_id).first()
        user_level = role.hierarcy_level if role else 1  # Not: modelde yazım hatası varsa korundu

        visible_airplanes = []
        for plane in evaluated_airplanes:
            plane_copy = dict(plane)
            if isinstance(plane_copy.get("violations"), list):
                plane_copy["violations"] = [
                    v for v in plane_copy["violations"]
                    if (
                        v.get("required_clearance_level", 1)
                        if isinstance(v, dict)
                        else getattr(v, "required_clearance_level", 1)
                    ) <= user_level
                ]
            visible_airplanes.append(plane_copy)

        return {
            "total": len(visible_airplanes),
            "airplanes": visible_airplanes
        }
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Uçak verileri çekilirken bir hata oluştu: {str(e)}"
        )
