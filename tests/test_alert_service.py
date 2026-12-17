from datetime import datetime, timedelta, timezone
from app.models import AlertSession
from app.services.alert_engine import process_alerts


class FakeQuery:
    def __init__(self, items):
        self._items = items

    def filter(self, *args, **kwargs):
        # process_alerts only works is AlertSession.status == "ACTIVE".
        return FakeQuery([item for item in self._items if item.status == "ACTIVE"])

    def all(self):
        return list(self._items)


class FakeDB:
    def __init__(self, initial_sessions=None):
        self.sessions = list(initial_sessions or [])
        self.added = []
        self.committed = False

    def query(self, model):
        return FakeQuery(self.sessions)

    def add(self, obj):
        self.added.append(obj)
        self.sessions.append(obj)

    def commit(self):
        self.committed = True


def test_new_violation_creates_active_session():
    db = FakeDB()
    planes = [
        {
            "icao24": "4baa01",
            "callsign": "THY101",
            "is_violating": True,
            "violated_zone_id": 10,
            "severity": "CRITICAL",
        }
    ]

    summary = process_alerts(planes, db)

    assert summary == {"new_alerts": 1, "active_alerts": 1, "closed_alerts": 0}
    assert db.committed is True
    assert len(db.added) == 1
    session = db.added[0]
    assert session.status == "ACTIVE"
    assert session.icao24 == "4baa01"
    assert session.geofence_id == 10
    assert session.severity == "CRITICAL"
    assert session.started_at == session.last_seen_at


def test_ongoing_violation_updates_last_seen_without_duplicate():
    old_time = datetime.now(timezone.utc) - timedelta(minutes=2)
    existing = AlertSession(
        icao24="4baa01",
        callsign="THY101",
        geofence_id=10,
        status="ACTIVE",
        severity="HIGH",
        started_at=old_time,
        last_seen_at=old_time,
        ended_at=None,
    )
    db = FakeDB([existing])
    planes = [
        {
            "icao24": "4baa01",
            "callsign": "THY101",
            "is_violating": True,
            "violated_zone_id": 10,
            "severity": "CRITICAL",
        }
    ]

    summary = process_alerts(planes, db)

    assert summary == {"new_alerts": 0, "active_alerts": 1, "closed_alerts": 0}
    assert len(db.added) == 0
    assert existing.status == "ACTIVE"
    assert existing.last_seen_at > old_time
    assert existing.severity == "CRITICAL"


def test_leaving_zone_marks_session_passive():
    old_time = datetime.now(timezone.utc) - timedelta(minutes=5)
    existing = AlertSession(
        icao24="4baa01",
        callsign="THY101",
        geofence_id=10,
        status="ACTIVE",
        severity="MEDIUM",
        started_at=old_time,
        last_seen_at=old_time,
        ended_at=None,
    )
    db = FakeDB([existing])

    summary = process_alerts([], db)

    assert summary == {"new_alerts": 0, "active_alerts": 0, "closed_alerts": 1}
    assert existing.status == "PASSIVE"
    assert existing.ended_at is not None


def test_risk_plane_does_not_create_alert():
    db = FakeDB()
    planes = [
        {
            "icao24": "4baa02",
            "callsign": "PGT202",
            "status": "RISK",
            "is_violating": False,
            "violated_zone_id": None,
            "severity": "WARNING",
        }
    ]

    summary = process_alerts(planes, db)

    assert summary == {"new_alerts": 0, "active_alerts": 0, "closed_alerts": 0}
    assert len(db.added) == 0


def test_missing_icao24_and_severity_use_fallbacks():
    db = FakeDB()
    planes = [
        {
            "icao24": "",
            "callsign": "MOCK01",
            "is_violating": True,
            "violated_zone_id": 3,
            "severity": None,
        }
    ]

    process_alerts(planes, db)

    assert db.added[0].icao24 == "MOCK01"
    assert db.added[0].severity == "WARNING"


def test_mixed_alert_transitions():
    old_time = datetime.now(timezone.utc) - timedelta(minutes=1)
    staying = AlertSession(
        icao24="stay01", callsign="S1", geofence_id=1, status="ACTIVE",
        severity="HIGH", started_at=old_time, last_seen_at=old_time, ended_at=None,
    )
    leaving = AlertSession(
        icao24="leave01", callsign="L1", geofence_id=1, status="ACTIVE",
        severity="HIGH", started_at=old_time, last_seen_at=old_time, ended_at=None,
    )
    db = FakeDB([staying, leaving])

    planes = [
        {"icao24": "stay01", "callsign": "S1", "is_violating": True, "violated_zone_id": 1, "severity": "HIGH"},
        {"icao24": "new01", "callsign": "N1", "is_violating": True, "violated_zone_id": 2, "severity": "CRITICAL"},
    ]

    summary = process_alerts(planes, db)

    assert summary == {"new_alerts": 1, "active_alerts": 2, "closed_alerts": 1}
    assert staying.status == "ACTIVE"
    assert leaving.status == "PASSIVE"
    assert len(db.added) == 1
    assert db.added[0].icao24 == "new01"
