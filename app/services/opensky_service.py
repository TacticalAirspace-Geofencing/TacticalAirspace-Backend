import time
import os
from http.client import responses

import httpx
from typing import List, Dict, Any

from sqlalchemy.sql.functions import current_time

#türkiye hava sahası koordinat kutusu(bounding box)
TURKEY_BBOX = {
    "lamin": 35.8,
    "lamax": 42.2,
    "lomin": 25.6,
    "lomax": 44.9
}

#harita güncelleme süresi
_cached_airplanes: List[Dict[str, Any]] = []
_last_fetch_time: float = 0.0
CACHE_TTL_SECONDS: float = 5.0


#map yenileme beş saniyeden kısa sürede yapıldıysa hali hazırda bellekteki bilgi gönderilir.
async def fetch_live_airplanes() -> List[Dict[str, Any]]:
    global _cached_airplanes, _last_fetch_time
    current_time = time.time()

    if _cached_airplanes and (current_time - _last_fetch_time < CACHE_TTL_SECONDS):
        return _cached_airplanes

    #giriş bilgileri okuma kısmı

    username = os.getenv("OPENSKY_USERNAME")
    password = os.getenv("OPENSKY_PASSWORD")

    url = "https://opensky-network.org/api/states/all"
    auth = (username, password) if username and password else None
    #sifre bulamazsa ziyaretci modunda calıstırır

    #asenkron http istemcisi ile baglantı kurma
    async with httpx.AsyncClient() as client:
        try:
            response = await client.get(url, params=TURKEY_BBOX, auth=auth, timeout=5.0)

            if response.status_code == 200:
                data = response.json()
                states = data.get("states", []) or []

                airplanes = []
                for state in states:
                    lon = state[5]
                    lat = state[6]

                    if lon is None or lat is None:  #koordinatları eksik uçakları atlar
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
                return _cached_airplanes
            else: #api yanıt vermezse bellekteki veriyi döner
                return _cached_airplanes

        except Exception as e:
            print(f"OpenSky API İstek Hatası: {e}")
            return _cached_airplanes
        #bağlantı koparsa veya hata çıkarsa sistemin çökmesini önler




"""
* state:    ICAO24 ➔ Uçağın transponder cihazına ait 24-bitlik benzersiz adres kodu[1][3].
* state[4]: Callsign ➔ Uçağın çağrı işareti / uçuş kodu (Örn: "THY123")[1][3].
* state[5]: Longitude ➔ Uçağın anlık boylam koordinatı[1][3].
* state[6]: Latitude ➔ Uçağın anlık enlem koordinatı[1][3].
* state[7]: Barometric Altitude ➔ Barometrik basınçla ölçülen uçuş yüksekliği (metre cinsinden)[1][3].
* state[8]: Velocity ➔ Uçağın yere göre hızı (metre/saniye cinsinden)[3].
* state[9]: True Track / Heading ➔ Uçağın kuzeye göre pusula yön açısı (0° - 360° arası derece cinsinden)
"""