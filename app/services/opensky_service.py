import asyncio
import os
import time
from typing import Any, Dict, List, Optional, Tuple

import httpx

TURKEY_BBOX = {
    "lamin": 35.8,
    "lamax": 42.2,
    "lomin": 25.6,
    "lomax": 44.9,
}

TOKEN_URL = "https://auth.opensky-network.org/auth/realms/opensky-network/protocol/openid-connect/token"
STATES_URL = "https://opensky-network.org/api/states/all"

ADSBFI_URL_TEMPLATE = "https://opendata.adsb.fi/api/v3/lat/{lat}/lon/{lon}/dist/{dist}"
ADSBFI_CENTERS = [
    (39.2, 30.0, 250),  # Batı / İç Anadolu
    (38.8, 36.8, 250),  # Orta-Güney / Doğu
    (39.0, 41.8, 250),  # Doğu
]
ADSBFI_HEADERS = {"User-Agent": "TacticalAirspaceRadar/1.0"}

FEET_TO_METERS = 0.3048
KNOTS_TO_MPS = 0.514444

_cached_airplanes: List[Dict[str, Any]] = []
_last_fetch_time: float = 0.0
CACHE_TTL_SECONDS: float = 20.0

_cached_token: Optional[str] = None
_token_expires_at: float = 0.0
_opensky_skip_until: float = 0.0
OPENSKY_COOLDOWN_SECONDS: float = 300.0

REQUEST_TIMEOUT = httpx.Timeout(connect=3.0, read=6.0, write=5.0, pool=3.0)


async def _get_oauth_token(
    client: httpx.AsyncClient,
    client_id: str,
    client_secret: str,
) -> Tuple[Optional[str], bool]:
    global _cached_token, _token_expires_at
    now = time.time()

    if _cached_token and now < _token_expires_at:
        return _cached_token, False

    try:
        token_resp = await client.post(
            TOKEN_URL,
            data={
                "grant_type": "client_credentials",
                "client_id": client_id,
                "client_secret": client_secret,
            },
        )
        if token_resp.status_code == 200:
            data = token_resp.json()
            _cached_token = data.get("access_token")
            expires_in = int(data.get("expires_in", 1800))
            _token_expires_at = now + max(expires_in - 60, 60)
            return _cached_token, False

        body_preview = (getattr(token_resp, "text", "") or "")[:200]
        print(
            f"[OPENSKY] Token hatası: {token_resp.status_code} | Body: {body_preview}",
            flush=True,
        )
        return None, False
    except (httpx.ConnectTimeout, httpx.ConnectError) as e:
        print(f"[OPENSKY] Token bağlantı hatası ({type(e).__name__}): {e or repr(e)}", flush=True)
        return None, True
    except Exception as e:
        print(f"[OPENSKY] Token isteği hatası ({type(e).__name__}): {e or repr(e)}", flush=True)
        return None, False


async def _fetch_from_opensky(
    client: httpx.AsyncClient,
) -> Tuple[Optional[List[Dict[str, Any]]], bool]:
    global _cached_token, _token_expires_at

    client_id = (os.getenv("OPENSKY_CLIENT_ID") or "").strip()
    client_secret = (os.getenv("OPENSKY_CLIENT_SECRET") or "").strip()

    try:
        headers: Dict[str, str] = {}
        used_auth = False

        if client_id and client_secret:
            token, unreachable = await _get_oauth_token(client, client_id, client_secret)
            if unreachable:
                return None, True
            if token:
                headers["Authorization"] = f"Bearer {token}"
                used_auth = True

        response = await client.get(STATES_URL, params=TURKEY_BBOX, headers=headers)

        if response.status_code == 401 and used_auth:
            _cached_token = None
            _token_expires_at = 0.0
            token, unreachable = await _get_oauth_token(client, client_id, client_secret)
            if unreachable:
                return None, True
            if token:
                response = await client.get(
                    STATES_URL,
                    params=TURKEY_BBOX,
                    headers={"Authorization": f"Bearer {token}"},
                )

        if response.status_code == 200:
            data = response.json()
            states = data.get("states", []) or []

            airplanes = []
            for state in states:
                lon = state[5]
                lat = state[6]
                if lon is None or lat is None:
                    continue

                airplanes.append({
                    "icao24": (state[0] or "").strip(),
                    "callsign": (state[1] or "N/A").strip(),
                    "longitude": float(lon),
                    "latitude": float(lat),
                    "altitude": float(state[7]) if state[7] is not None else 0.0,
                    "velocity": float(state[8]) if state[8] is not None else 0.0,
                    "heading": float(state[10]) if state[10] is not None else 0.0,
                })

            print(
                f"[OPENSKY] Başarılı: {len(airplanes)} uçak (auth={'oauth2' if used_auth else 'anon'}).",
                flush=True,
            )
            return airplanes, False

        resp_headers = getattr(response, "headers", {}) or {}
        retry_after = resp_headers.get("X-Rate-Limit-Retry-After-Seconds")
        body_preview = (getattr(response, "text", "") or "")[:200]
        print(
            f"[OPENSKY] HATA Status: {response.status_code} | "
            f"Retry-After: {retry_after} | Body: {body_preview}",
            flush=True,
        )
        return None, response.status_code in (403, 429)

    except (httpx.ConnectTimeout, httpx.ConnectError) as e:
        print(f"[OPENSKY] Bağlantı hatası ({type(e).__name__}): {e or repr(e)}", flush=True)
        return None, True
    except Exception as e:
        print(f"[OPENSKY] İstek Hatası ({type(e).__name__}): {e or repr(e)}", flush=True)
        return None, False


async def _fetch_from_adsbfi(client: httpx.AsyncClient) -> Optional[List[Dict[str, Any]]]:
    merged: Dict[str, Dict[str, Any]] = {}
    had_success = False

    for idx, (center_lat, center_lon, dist_nm) in enumerate(ADSBFI_CENTERS):
        if idx > 0:
            await asyncio.sleep(1.1)

        url = ADSBFI_URL_TEMPLATE.format(lat=center_lat, lon=center_lon, dist=dist_nm)
        try:
            response = await client.get(url, headers=ADSBFI_HEADERS)
            if response.status_code != 200:
                body_preview = (getattr(response, "text", "") or "")[:200]
                print(
                    f"[ADSBFI] HATA Status: {response.status_code} | Body: {body_preview}",
                    flush=True,
                )
                break

            data = response.json()
            aircraft_list = data.get("aircraft") or data.get("ac") or []
            had_success = True

            for ac in aircraft_list:
                lat = ac.get("lat")
                lon = ac.get("lon")
                icao24 = (ac.get("hex") or "").strip().lower()
                if not icao24 or lat is None or lon is None:
                    continue

                lat_f = float(lat)
                lon_f = float(lon)
                if not (
                    TURKEY_BBOX["lamin"] <= lat_f <= TURKEY_BBOX["lamax"]
                    and TURKEY_BBOX["lomin"] <= lon_f <= TURKEY_BBOX["lomax"]
                ):
                    continue

                raw_alt = ac.get("alt_baro")
                if raw_alt == "ground":
                    alt_meters = 0.0
                elif isinstance(raw_alt, (int, float)):
                    alt_meters = max(float(raw_alt) * FEET_TO_METERS, 0.0)
                elif isinstance(ac.get("alt_geom"), (int, float)):
                    alt_meters = max(float(ac["alt_geom"]) * FEET_TO_METERS, 0.0)
                else:
                    alt_meters = 0.0

                raw_gs = ac.get("gs")
                raw_track = ac.get("track")

                merged[icao24] = {
                    "icao24": icao24,
                    "callsign": (ac.get("flight") or "").strip() or "N/A",
                    "longitude": lon_f,
                    "latitude": lat_f,
                    "altitude": alt_meters,
                    "velocity": float(raw_gs) * KNOTS_TO_MPS if isinstance(raw_gs, (int, float)) else 0.0,
                    "heading": float(raw_track) if isinstance(raw_track, (int, float)) else 0.0,
                }
        except Exception as e:
            print(f"[ADSBFI] İstek Hatası ({type(e).__name__}): {e or repr(e)}", flush=True)
            break

    if not had_success:
        return None

    airplanes = list(merged.values())
    print(f"[ADSBFI] Başarılı: {len(airplanes)} uçak alındı.", flush=True)
    return airplanes


async def fetch_live_airplanes() -> List[Dict[str, Any]]:
    global _cached_airplanes, _last_fetch_time, _opensky_skip_until
    current_time = time.time()

    if _last_fetch_time == 0.0:
        _opensky_skip_until = 0.0
    elif current_time - _last_fetch_time < CACHE_TTL_SECONDS:
        return _cached_airplanes

    async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
        if current_time >= _opensky_skip_until:
            opensky_planes, unreachable = await _fetch_from_opensky(client)
            if opensky_planes is not None:
                _cached_airplanes = opensky_planes
                _last_fetch_time = current_time
                return _cached_airplanes
            if unreachable:
                _opensky_skip_until = current_time + OPENSKY_COOLDOWN_SECONDS
                print(
                    f"[OPENSKY] {int(OPENSKY_COOLDOWN_SECONDS)} sn atlanıyor, adsb.fi yedeğine geçiliyor...",
                    flush=True,
                )

        adsbfi_planes = await _fetch_from_adsbfi(client)
        if adsbfi_planes is not None:
            _cached_airplanes = adsbfi_planes
            _last_fetch_time = current_time
            return _cached_airplanes

    _last_fetch_time = current_time
    return _cached_airplanes
