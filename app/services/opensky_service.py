import time
import os
import httpx
from typing import List, Dict, Any, Optional

# Türkiye hava sahası koordinat kutusu (bounding box)
TURKEY_BBOX = {
    "lamin": 35.8,
    "lamax": 42.2,
    "lomin": 25.6,
    "lomax": 44.9
}

TOKEN_URL = "https://auth.opensky-network.org/auth/realms/opensky-network/protocol/openid-connect/token"
STATES_URL = "https://opensky-network.org/api/states/all"

_cached_airplanes: List[Dict[str, Any]] = []
_last_fetch_time: float = 0.0
CACHE_TTL_SECONDS: float = 20.0

_cached_token: Optional[str] = None
_token_expires_at: float = 0.0

# Frontend timeout sınırının altında kalması için kısa limitler
REQUEST_TIMEOUT = httpx.Timeout(connect=3.0, read=5.0, write=5.0, pool=3.0)


async def _get_oauth_token(
    client: httpx.AsyncClient,
    client_id: str,
    client_secret: str,
) -> Optional[str]:
    global _cached_token, _token_expires_at
    now = time.time()

    if _cached_token and now < _token_expires_at:
        return _cached_token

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
            return _cached_token

        body_preview = (getattr(token_resp, "text", "") or "")[:200]
        print(
            f"[OPENSKY] Token hatası: {token_resp.status_code} | Body: {body_preview}",
            flush=True,
        )
    except Exception as e:
        print(f"[OPENSKY] Token isteği hatası ({type(e).__name__}): {e}", flush=True)

    return None


async def fetch_live_airplanes() -> List[Dict[str, Any]]:
    global _cached_airplanes, _last_fetch_time, _cached_token, _token_expires_at
    current_time = time.time()

    # Cache boş olsa bile hata/timeout sonrası 20 sn boyunca tekrar OpenSky'da bekleme
    if _last_fetch_time > 0 and (current_time - _last_fetch_time < CACHE_TTL_SECONDS):
        return _cached_airplanes

    client_id = (os.getenv("OPENSKY_CLIENT_ID") or "").strip()
    client_secret = (os.getenv("OPENSKY_CLIENT_SECRET") or "").strip()

    async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
        try:
            headers = {}
            used_auth = False

            if client_id and client_secret:
                token = await _get_oauth_token(client, client_id, client_secret)
                if token:
                    headers["Authorization"] = f"Bearer {token}"
                    used_auth = True

            response = await client.get(STATES_URL, params=TURKEY_BBOX, headers=headers)

            # 30 dakikalık token süresi dolduysa tek sefer yenileyip tekrar dene
            if response.status_code == 401 and used_auth:
                _cached_token = None
                _token_expires_at = 0.0
                print("[OPENSKY] Token 401 verdi, yenileniyor...", flush=True)
                token = await _get_oauth_token(client, client_id, client_secret)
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

                _cached_airplanes = airplanes
                _last_fetch_time = current_time
                print(
                    f"[OPENSKY] Başarılı: {len(airplanes)} uçak (auth={'oauth2' if used_auth else 'anon'}).",
                    flush=True,
                )
                return _cached_airplanes

            _last_fetch_time = current_time
            resp_headers = getattr(response, "headers", {}) or {}
            retry_after = resp_headers.get("X-Rate-Limit-Retry-After-Seconds")
            body_preview = (getattr(response, "text", "") or "")[:200]
            print(
                f"[OPENSKY] HATA Status: {response.status_code} | "
                f"Retry-After: {retry_after} | Body: {body_preview}",
                flush=True,
            )
            return _cached_airplanes

        except Exception as e:
            _last_fetch_time = current_time
            print(f"[OPENSKY] İstek Hatası ({type(e).__name__}): {e}", flush=True)
            return _cached_airplanes
