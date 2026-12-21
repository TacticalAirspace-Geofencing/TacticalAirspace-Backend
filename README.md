# Tactical Airspace Radar & Geofencing System (Backend)

![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-REST_API-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-PostGIS-336791?logo=postgresql&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-GeoAlchemy2-D71F00)
![Deployed on Railway](https://img.shields.io/badge/Deploy-Railway-0B0D0E?logo=railway)

A FastAPI-based backend for real-time airspace monitoring, 3D geofence violation detection (horizontal polygon + vertical altitude corridor), stateful alert lifecycle management, and clearance-level-based access control (RBAC) over the Turkish airspace bounding box.

> **Disclaimer:** This is an **academic simulation project**. Airspace zone polygons and labels stored in `test_zones.json` are synthetic/publicly available reference coordinates intended strictly for software engineering, geospatial modeling, and educational testing.

---

## Key Features

- **Resilient Live Telemetry Ingestion (`OpenSky` + `adsb.fi` Fallback)**
  - Fetches live aircraft states within the Turkey bounding box (`lat: 35.8–42.2`, `lon: 25.6–44.9`) from the **OpenSky Network REST API** using **OAuth2 Client Credentials** (`Bearer` token caching with automatic refresh on `401`).
  - Automatically fails over to **adsb.fi Open Data API v3** on OpenSky `ConnectTimeout`, `ConnectError`, `403`, or `429` responses, applying a 5-minute cooldown (`300s`) before retrying OpenSky.
  - Scans Turkish airspace across three overlapping 250 NM circles respecting `adsb.fi`'s 1 req/sec rate limit (`1.1s` spacing), deduplicates aircraft by `icao24`, normalizes units (feet → meters, knots → m/s), and caches snapshots in memory for `20s`.
  - Includes a deterministic simulation toggle (`?mock=true`) that appends 4 synthetic test aircraft (`TEST-INC1`, `TEST-ESB1`, `TEST-HIGH`, `TEST-RISK`) for demonstrating violation and buffer-zone scenarios offline.

- **3D Geospatial Rule Engine & Criticality-Based Severity**
  - Converts PostGIS `POLYGON` geometries (`SRID 4326`) to Shapely polygons for point-in-polygon and vertical altitude range checks (`min_altitude <= altitude <= max_altitude`).
  - Evaluates a configurable horizontal buffer zone (`0.05°` default) around each restricted area to flag approaching aircraft as `RISK` (`WARNING`) prior to breach.
  - Resolves overlapping restricted zones by selecting the violated zone with the highest `required_clearance_level`.
  - Assigns alert severity strictly by **violated zone criticality** (not anomaly heuristics):
    | Clearance Level | Status | Severity |
    | :---: | :---: | :---: |
    | `>= 3` | `VIOLATION` | `CRITICAL` |
    | `2` | `VIOLATION` | `HIGH` |
    | `1` | `VIOLATION` | `MEDIUM` |
    | Buffer (`0.05°`) | `RISK` | `WARNING` |
    | Outside | `SAFE` | `null` |

- **Stateful Alert Lifecycle Management**
  - Persists active breaches in the `alert_session` table (`ACTIVE` → `PASSIVE`).
  - Prevents duplicate alert spam by updating `last_seen_at` and `severity` on ongoing `(icao24, geofence_id)` violations.
  - Automatically closes sessions (`status="PASSIVE"`, sets `ended_at`) when an aircraft exits the zone.
  - Wraps alert persistence in rollback protection so a transient database error never brings down the live radar feed.

- **JWT Authentication & Clearance-Based Visibility (RBAC)**
  - `bcrypt` password hashing via `passlib` and `HS256` JWT bearer tokens (`120 min` expiry) via `python-jose`.
  - `GET /geofences/` returns only active zones matching `required_clearance_level <= user_level`.
  - `GET /airplanes/live` evaluates **all** active zones for alert generation regardless of caller rank, then masks violation metadata exceeding the authenticated user's clearance level.

- **Transaction Pooler Safe PostgreSQL Setup**
  - Configured with SQLAlchemy + `psycopg` v3, `pool_pre_ping=True`, `pool_recycle=300`, `connect_timeout=5`, and `prepare_threshold=None` to avoid `DuplicatePreparedStatement` (`_pg3_0`) errors behind Supabase Transaction Pooler (`port 6543`).

---

## Tech Stack

- **Framework:** FastAPI, Uvicorn, Pydantic (`EmailStr`)
- **Database & GIS:** PostgreSQL with PostGIS (Supabase), SQLAlchemy, GeoAlchemy2, Shapely, `psycopg` (v3)
- **HTTP & Concurrency:** `httpx` (async client with split connect/read timeouts)
- **Security:** `python-jose` (JWT), `passlib` (`bcrypt`)
- **Testing:** `pytest`
- **Deployment:** Railway (EU West)

---

## Architecture & Class Diagram

GitHub renders the Mermaid diagram below natively:

```mermaid
classDiagram
    direction TB

    namespace Routers {
        class AuthRouter {
            <<router>>
            +register(user_data, db) UserResponse
            +login(form_data, db) Token
            +get_me(current_user) UserResponse
        }
        class AirplanesRouter {
            <<router>>
            +MOCK_TEST_PLANES: List~Dict~
            +get_live_airplanes_route(mock, db, current_user) AircraftListResponse
        }
        class GeofencesRouter {
            <<router>>
            +get_user_clearance(db, user) int
            +serialize_geofence(gf) GeofenceResponse
            +get_geofences(db, current_user) List~GeofenceResponse~
        }
        class AlertsRouter {
            <<router>>
            +get_alerts(status, db, current_user) List~AlertSessionResponse~
        }
    }

    namespace Services_And_Core {
        class OpenSkyService {
            <<service>>
            +TURKEY_BBOX: Dict
            +CACHE_TTL_SECONDS: float
            +OPENSKY_COOLDOWN_SECONDS: float
            +fetch_live_airplanes() List~Dict~
            -_get_oauth_token(client, client_id, client_secret) Tuple
            -_fetch_from_opensky(client) Tuple
            -_fetch_from_adsbfi(client) List~Dict~
        }
        class RuleEngine {
            <<service>>
            +get_severity_level(clearance_level) str
            +evaluate_airspace_violations(airplanes, geofences, buffer_distance) List~Dict~
        }
        class AlertEngine {
            <<service>>
            +process_alerts(evaluated_airplanes, db) Dict
        }
        class Security {
            <<utility>>
            +SECRET_KEY: str
            +ALGORITHM: str
            +ACCESS_TOKEN_EXPIRE_MINUTES: int
            +hash_password(password) str
            +verify_password(plain_password, hashed_password) bool
            +create_access_token(data, expires_delta) str
        }
        class Dependencies {
            <<middleware>>
            +oauth2_scheme: OAuth2PasswordBearer
            +get_current_user(token, db) User
        }
        class Seed {
            <<utility>>
            +seed_geofences(db) None
        }
        class Database {
            <<infrastructure>>
            +DATABASE_URL: str
            +engine: Engine
            +SessionLocal: sessionmaker
            +get_db() Session
        }
    }

    namespace Entities {
        class Role {
            <<entity>>
            +id: BigInteger (PK)
            +role_name: String
            +hierarcy_level: BigInteger
            +description: String [0..1]
        }
        class User {
            <<entity>>
            +user_id: BigInteger (PK)
            +user_name: String
            +email: String
            +password_hashed: String
            +is_active: Boolean
            +role_id: BigInteger (FK)
        }
        class Geofence {
            <<entity>>
            +id: BigInteger (PK)
            +name: String
            +zone_type: String
            +min_altitude: Float
            +max_altitude: Float
            +required_clearance_level: BigInteger
            +is_active: Boolean
            +geom: Geometry(POLYGON, 4326)
        }
        class AlertSession {
            <<entity>>
            +id: BigInteger (PK)
            +icao24: String
            +callsign: String [0..1]
            +geofence_id: BigInteger (FK)
            +status: String
            +severity: String
            +started_at: DateTime
            +last_seen_at: DateTime
            +ended_at: DateTime [0..1]
        }
    }

    Role "1" --> "0..*" User : assigns
    Geofence "1" --> "0..*" AlertSession : triggers

    AuthRouter ..> Dependencies : uses
    AuthRouter ..> Security : hashes & signs JWT
    AuthRouter ..> User : reads/writes
    AuthRouter ..> Role : queries

    AirplanesRouter ..> Dependencies : uses
    AirplanesRouter ..> OpenSkyService : fetches telemetry
    AirplanesRouter ..> RuleEngine : evaluates rules
    AirplanesRouter ..> AlertEngine : manages sessions
    AirplanesRouter ..> Geofence : queries active zones
    AirplanesRouter ..> Role : checks clearance

    GeofencesRouter ..> Dependencies : uses
    GeofencesRouter ..> Geofence : queries
    GeofencesRouter ..> Role : checks clearance

    AlertsRouter ..> Dependencies : uses
    AlertsRouter ..> AlertSession : queries

    Dependencies ..> Security : decodes JWT
    Dependencies ..> User : loads active user
    Dependencies ..> Database : get_db
    RuleEngine ..> Geofence : reads polygon & alt
    AlertEngine ..> AlertSession : creates/updates/closes
    Seed ..> Geofence : syncs test_zones.json
```

> *Note:* Live aircraft are transient telemetry objects rather than persisted rows; therefore `AlertSession` stores `icao24` and `callsign` directly instead of referencing an aircraft foreign key. The column name `hierarcy_level` reflects the current ORM definition and API schema.

---

## Project Structure

```text
.
├── app/
│   ├── main.py                  # FastAPI entrypoint, table creation, geofence seeding
│   ├── database.py              # SQLAlchemy engine & session dependency (psycopg v3)
│   ├── models.py                # ORM models (Role, User, Geofence, AlertSession)
│   ├── schemas.py               # Pydantic request/response DTOs
│   ├── security.py              # bcrypt hashing & JWT helpers
│   ├── dependencies.py          # OAuth2 bearer dependency (get_current_user)
│   ├── seed.py                  # Syncs test_zones.json into PostGIS geofence table
│   ├── routers/
│   │   ├── auth.py              # /auth endpoints
│   │   ├── airplanes.py         # /airplanes/live endpoint & synthetic mock planes
│   │   ├── geofences.py         # /geofences endpoint (GeoJSON, clearance-filtered)
│   │   └── alerts.py            # /alerts endpoint (ACTIVE/PASSIVE history)
│   └── services/
│       ├── opensky_service.py   # OpenSky OAuth2 + adsb.fi v3 fallback + TTL cache
│       ├── rule_engine.py       # Shapely polygon, altitude & buffer evaluation
│       └── alert_engine.py      # AlertSession state machine & deduplication
├── tests/
│   └── test_alert_service.py    # Unit tests for alert session lifecycle
├── .env.example                 # Placeholder environment variables template
├── .gitignore
├── test_zones.json              # Reference airspace zone polygons (academic test data)
└── requirements.txt             # Python dependencies
```

---

## API Reference

Interactive OpenAPI documentation is available at `/docs` (Swagger UI) and `/redoc` once the server is running.

| Method | Endpoint | Auth | Description |
| :--- | :--- | :---: | :--- |
| `GET` | `/` | No | Health check (`Tactical Airspace Radar System is running.`) |
| `POST` | `/auth/register` | No | Register a new account (`user_name`, `email`, `password`, `role_id`) |
| `POST` | `/auth/login` | No | OAuth2 form login (`username` accepts username or email, `password`) → JWT |
| `GET` | `/auth/me` | Bearer | Returns the authenticated user's profile |
| `GET` | `/geofences/` | Bearer | Active geofences (`GeoJSON Polygon`) visible at the user's clearance level |
| `GET` | `/airplanes/live?mock=false` | Bearer | Live aircraft (plus 4 mock aircraft when `mock=true`), evaluated statuses, and RBAC-filtered violation metadata |
| `GET` | `/alerts/?status=ACTIVE` | Bearer | Alert sessions ordered newest first (`status`: `ACTIVE`, `PASSIVE`, or omitted for all) |

### Example Request (`GET /airplanes/live?mock=true`)

```bash
curl -X GET "[http://127.0.0.1:8000/airplanes/live?mock=true](http://127.0.0.1:8000/airplanes/live?mock=true)" \
  -H "Authorization: Bearer <ACCESS_TOKEN>"
```

```json
{
  "total": 4,
  "airplanes": [
    {
      "icao24": "test01",
      "callsign": "TEST-INC1",
      "status": "VIOLATION",
      "longitude": 35.415,
      "latitude": 37.004,
      "altitude": 3500.0,
      "velocity": 210.0,
      "heading": 90.0,
      "is_violating": true,
      "severity": "CRITICAL",
      "violated_zone_id": 1,
      "violated_zone_name": "Example Restricted Zone",
      "violated_zone_type": "NO_FLY"
    }
  ]
}
```

---

## Environment Variables

Copy `.env.example` to `.env` and replace the placeholder values with your own credentials (never commit `.env` or OpenSky's downloaded `credentials.json` to Git):

```env
# Database (PostgreSQL + PostGIS, e.g. Supabase pooler: 6543 Transaction / 5432 Session)
DATABASE_URL=postgresql+psycopg://DB_USER:DB_PASSWORD@YOUR_DB_HOST:6543/postgres?sslmode=require

# JWT Security (generate with: openssl rand -hex 32)
SECRET_KEY=replace_with_a_strong_random_secret_key
ALGORITHM=HS256

# Optional: OpenSky Network OAuth2 API Client credentials
# Leave blank to fall back to anonymous OpenSky / adsb.fi v3
OPENSKY_CLIENT_ID=your-username-api-client
OPENSKY_CLIENT_SECRET=your_opensky_client_secret
```

| Variable | Required | Description |
| :--- | :---: | :--- |
| `DATABASE_URL` | Yes | PostgreSQL/PostGIS connection URI (e.g. Supabase Session/Transaction Pooler using `postgresql+psycopg://...` or `postgresql://...`) |
| `SECRET_KEY` | Yes | Strong random secret used to sign JWT tokens |
| `ALGORITHM` | No | JWT signing algorithm (default: `HS256`) |
| `OPENSKY_CLIENT_ID` | No | OpenSky Network OAuth2 API Client ID (`*-api-client`). If omitted, falls back to anonymous OpenSky / `adsb.fi` |
| `OPENSKY_CLIENT_SECRET` | No | OpenSky Network OAuth2 API Client Secret |

> **Security Tip:** Make sure `.env`, `credentials.json`, `.venv/`, `__pycache__/`, and `.pytest_cache/` are listed in `.gitignore`. Only commit `.env.example` with fake/placeholder values.

---

## Local Setup & Running

1. **Clone the repository and create a virtual environment:**
   ```bash
   git clone <repo-url>
   cd <repo-folder>
   python -m venv .venv
   source .venv/bin/activate   # Windows: .venv\Scripts\activate
   ```

2. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure environment variables:**
   Copy the template file and fill in your credentials:
   ```bash
   cp .env.example .env        # Windows (cmd): copy .env.example .env
   ```
   Ensure your PostgreSQL database has the **PostGIS** extension enabled:
   ```sql
   CREATE EXTENSION IF NOT EXISTS postgis;
   ```

4. **Start the development server:**
   ```bash
   uvicorn app.main:app --reload
   ```
   On startup, the backend initializes tables (`create_all`) and syncs `test_zones.json` into the `geofence` table. Open `http://127.0.0.1:8000/docs` to test endpoints interactively.

### Production Start Command (Railway)

```bash
uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

---

## Testing

Run the unit test suite with:

```bash
pytest
```

Current unit tests (`tests/test_alert_service.py`) cover:
- Creating `ACTIVE` sessions on new violations
- Updating `last_seen_at` and `severity` without creating duplicates during ongoing violations
- Transitioning sessions to `PASSIVE` with `ended_at` when aircraft leave restricted airspace
- Ensuring `RISK` (buffer proximity) aircraft do not trigger `AlertSession` entries

---

## Companion Client

This backend is designed to pair with a **Streamlit** frontend client (login/register, simulation mode toggle, live polling map with `VIOLATION` / `RISK` / `SAFE` color coding, and tabular telemetry view).

---

## Security & Hardening Roadmap

Planned improvements before running in an open/unrestricted production environment:
- Force default lowest-privilege role on `POST /auth/register` instead of accepting `role_id` from the client payload
- Remove any fallback literal for `SECRET_KEY` and fail fast on startup if unset
- Apply clearance-level filtering and pagination limits to `GET /alerts/`
- Replace raw exception strings in `500` responses with generic messages while logging details server-side
- Add rate limiting on `/auth/*` and `/airplanes/live`, plus `CORSMiddleware` if connecting browser-based clients
- Add database migrations (Alembic) and expand automated test coverage across `rule_engine.py`, `opensky_service.py`, and API routes
- Add a clean `adsb.fi` attribution notice on any connected frontend UI

---

## Data Source Attribution

- **Primary Telemetry:** [OpenSky Network](https://opensky-network.org) (OAuth2 REST API)
- **Fallback Telemetry:** [adsb.fi](https://adsb.fi) (Open Data API v3, non-commercial/academic use)
