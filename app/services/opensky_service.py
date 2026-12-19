import time
import os
import httpx
from typing import List, Dict, Any

# Türkiye hava sahası koordinat kutusu (bounding box)
TURKEY_BBOX = {
    "lamin": 35.8,
    "lamax": 42.2,
    "lomin": 25.6,
    "lomax": 44.9
}

# Harita güncelleme süresi (OpenSky hız sınırını korumak için 20 sn)
_cached_airplanes: List[Dict[str, Any]] = []
_last_fetch_time: float = 0.0
CACHE_TTL_SECONDS: float = 20.0


async def fetch_live_airplanes() -> List[Dict[str, Any]]:
    global _cached_airplanes, _last_fetch_time
    current_time = time.time()

    if _cached_airplanes and (current_time - _last_fetch_time < CACHE_TTL_SECONDS):
        return _cached_airplanes

    username = os.getenv("OPENSKY_USERNAME")
    password = os.getenv("OPENSKY_PASSWORD")

    url = "https://opensky-network.org/api/states/all"
    auth = (username, password) if username and password else None
    used_auth = auth is not None

    async with httpx.AsyncClient(timeout=15.0) as client:
        try:
            response = await client.get(url, params=TURKEY_BBOX, auth=auth)

            # Railway Variables içindeki bilgi 401 verirse anonim moda düş
            if response.status_code == 401 and auth is not None:
                print(
                    "[OPENSKY] Auth 401 verdi, anonim moda geçiliyor...",
                    flush=True,
                )
                used_auth = False
                response = await client.get(url, params=TURKEY_BBOX)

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

                _cached_airplanes = airplanes
                _last_fetch_time = current_time
                print(
                    f"[OPENSKY] Başarılı: {len(airplanes)} uçak alındı (auth={'yes' if used_auth else 'no'}).",
                    flush=True,
                )
                return _cached_airplanes

            headers = getattr(response, "headers", {}) or {}
            retry_after = headers.get("X-Rate-Limit-Retry-After-Seconds")
            body_preview = (getattr(response, "text", "") or "")[:200]
            print(
                f"[OPENSKY] HATA Status: {response.status_code} | "
                f"Retry-After: {retry_after} | Body: {body_preview}",
                flush=True,
            )
            return _cached_airplanes

        except Exception as e:
            print(
                f"[OPENSKY] İstek Hatası ({type(e).__name__}): {e}",
                flush=True,
            )
            return _cached_airplanes
