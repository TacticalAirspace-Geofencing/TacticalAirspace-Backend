from datetime import datetime,timezone
from typing import List, Dict, Any
from sqlalchemy.orm import Session
from app.models import AlertSession

def process_alerts(evaluated_airplanes: List[Dict[str, Any]], db: Session) -> Dict[str,int]:
    """
    Rule Engine'den gelen uçak durumlarına göre veritabanındaki AlertSession kayıtlarını yönetir.
    - İlk ihlalde ACTIVE oturum başlatır.
    - Uçak içeride kaldıkça yeni kayıt açmaz, sadece last\_seen\_at günceller (spam önleme).
    - Uçak bölgeden çıktığında ACTIVE oturumu PASSIVE yapar.
    """
    now = datetime.now(timezone.utc)

# 1. Veritabanındaki tüm ACTIVE alarmları tek seferde çekip (icao24, geofence\_id) ile eşleştiriyoruz

    active_sessions = db.query(AlertSession).filter(AlertSession.status == "ACTIVE").all()
    active_map = {
        (session.icao24, session.geofence_id): session
        for session in active_sessions
    }

    current_violations = set()
    new_alert_count = 0
    closed_alerts_count = 0

# 2. Güncel uçak listesini tarayıp ihlal yapanları işliyoruz

    for plane in evaluated_airplanes:
        if plane.get("is_violating") and plane.get("violated_zone_id") is not None:
            icao24 = plane.get("icao24") or plane.get("callsign") or "UNKNOWN"
            geofence_id = plane["violated_zone_id"]
            key = (icao24, geofence_id)

            current_violations.add(key)

            if key in active_map:
                #Uçak zaten içeride yeni alarm açmıyoruz son görülme zamanını güncelliyoruz
                existing_session = active_map[key]
                existing_session.last_seen_at = now
                if plane.get("severity"):
                    existing_session.severity = plane["severity"]

            else:
                #Uçak bölgeye ilk defa girdiyse yeni ACTIVE AlertSession başlatıyo
                new_session = AlertSession(
                    icao24 = icao24,
                    callsign=plane.get("callsign"),
                    geofence_id=geofence_id,
                    status="ACTIVE",
                    severity=plane.get("severity") or "WARNING",
                    started_at=now,
                    last_seen_at=now
                )
                db.add(new_session)
                new_alert_count += 1

#3.Önceden ACTIVE olup şu an ihlal listesinde olmayan oturumları PASSIVE yapıyoruz

    for key, session in active_map.items():
        if key not in current_violations:
            session.status = "PASSIVE"
            session.ended_at = now
            closed_alerts_count += 1

    db.commit()

    return{
        "new_alerts": new_alert_count,
        "active_alerts": len(current_violations),
        "closed_alerts": closed_alerts_count
    }