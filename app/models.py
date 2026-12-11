from cryptography.hazmat.asn1 import Default
from sqlalchemy import Column, String, BigInteger, Boolean, ForeignKey, Float
from sqlalchemy.orm import relationship
from app.database import base
from geoalchemy2 import Geometry
from datetime import datetime, timezone
from sqlalchemy import Column, String, BigInteger, Boolean, ForeignKey, Float, DateTime


class Role(base):
    __tablename__ = "roles"
    id = Column(BigInteger, primary_key=True, index=True, autoincrement=True)
    role_name = Column(String, nullable=False)
    hierarcy_level = Column(BigInteger, nullable=False)
    description = Column(String, nullable=True)

    users = relationship("User", back_populates="role")

class User(base):
    __tablename__ = "users"
    user_id = Column(BigInteger, primary_key=True, autoincrement=True, index=True)
    user_name = Column(String, unique=True, nullable=False, index=True)
    email = Column(String, unique=True, nullable=False, index=True)
    password_hashed = Column(String, nullable=False)
    is_active = Column(Boolean, default=True)

    role_id = Column(BigInteger, ForeignKey("roles.id"), nullable=False)#ForeignKey
    role = relationship("Role", back_populates="users")

class Geofence(base):
    __tablename__ = "geofence"
    id = Column(BigInteger, primary_key=True, autoincrement=True, index=True)
    name = Column(String, nullable=False)
    zone_type = Column(String, nullable=False, default ="NO_FLY")
    min_altitude = Column(Float, default=0.0)
    max_altitude = Column(Float, default=15000.0)
    required_clearance_level = Column(BigInteger, default=1)
    is_active = Column(Boolean, default=True)
    geom = Column(Geometry(geometry_type="POLYGON", srid=4326), nullable=False)

class AlertSession(base):
    __tablename__ = "alert_session"

    id = Column(BigInteger, primary_key=True, autoincrement=True, index=True)
    icao24 = Column(String, nullable=False, index=True)
    callsign = Column(String,nullable=True)

    geofence_id = Column(BigInteger, ForeignKey("geofence.id"), nullable=False)
    status = Column(String, nullable=False, default="ACTIVE")
    severity = Column(String, nullable=False)

    started_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    last_seen_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    ended_at = Column(DateTime(timezone=True), nullable=True)

    geofence = relationship("Geofence")
