from pydantic import BaseModel, EmailStr
from typing import Optional, List, Literal, Dict, Any
from datetime import datetime

# OpenSky Uçak Şeması
class AircraftSchema(BaseModel):
    icao24: str
    callsign: Optional[str] = "N/A"
    status: str = "SAFE"
    longitude: float
    latitude: float
    altitude: float
    velocity: float
    heading: float
    is_violating: bool = False
    severity: Optional[str] = None
    violated_zone_id: Optional[int] = None
    violated_zone_name: Optional[str] = None
    violated_zone_type: Optional[str] = None

class AircraftListResponse(BaseModel):
    total: int
    airplanes: List[AircraftSchema]

#ROLE SCHEMAS:
class RoleCreate(BaseModel):
    role_name: str
    hierarcy_level: int
    description: Optional[str] = None

class RoleResponse(RoleCreate):
    id: int
    class Config:
        from_attributes = True#converter JSON

#USER SCHEMAS:
class UserCreate(BaseModel):
    user_name: str
    email: EmailStr
    password: str
    role_id: int

class UserLogin(BaseModel):
    user_name: str
    password: str

class UserResponse(BaseModel):
    user_id: int
    user_name: str
    email: str
    role_id: int
    is_active: bool
    class Config:
        from_attributes = True# JSON

class LoginResponse(BaseModel):
    message: str
    user: UserResponse

#TOKEN SCHEMAS:
class Token(BaseModel):
    access_token: str
    token_type: str

class TokenData(BaseModel):
    user_id: Optional[int] = None
    user_name: Optional[str] = None

#GOFENCE SCHEMAS:
class GeoJSONPolygon(BaseModel):
    type: Literal["Polygon"] #Polygones datas which is implemented in JSON file
    coordinates: List[List[List[float]]]

class GeofenceCreate(BaseModel):
    name: str
    zone_type: str = "NO_FLY"
    min_altitude: float = 0.0
    max_altitude: float = 15000.0
    required_clearance_level: int = 1
    geometry: GeoJSONPolygon

class GeofenceResponse(BaseModel):
    id: int
    name: str
    zone_type: str
    min_altitude: float
    max_altitude: float
    required_clearance_level: int
    is_active: bool
    geometry: Dict[str, Any]

    class Config:
        from_attributes = True # Reads db object, and convert json.

class AlertSessionResponse(BaseModel):
    id: int
    icao24: str
    callsign: Optional[str] = None
    geofence_id: int
    status: str
    severity: str
    started_at: datetime
    last_seen_at: datetime
    ended_at: Optional[datetime] = None

    class Config:
        from_attributes = True

#NOTE: Pydantic db_user['user_id'] >>> wrong but, Pydantic db_user.user_id >>> true. So pydantic important
#NOTE-2: EmailStr check the email addresses "@,.com,.org...".