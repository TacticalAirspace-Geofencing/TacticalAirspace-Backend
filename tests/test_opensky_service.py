import asyncio
import pytest
import app.services.opensky_service as opensky_service


class FakeResponse:
    def __init__(self, status_code, payload=None):
        self.status_code = status_code
        self._payload = payload or {}

    def json(self):
        return self._payload


class FakeAsyncClient:
    call_count = 0
    response = None
    should_raise = False

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def get(self, *args, **kwargs):
        FakeAsyncClient.call_count += 1
        if FakeAsyncClient.should_raise:
            raise RuntimeError("Ağ hatası simülasyonu")
        return FakeAsyncClient.response


@pytest.fixture(autouse=True)
def reset_opensky_cache(monkeypatch):
    opensky_service._cached_airplanes = []
    opensky_service._last_fetch_time = 0.0
    FakeAsyncClient.call_count = 0
    FakeAsyncClient.should_raise = False
    FakeAsyncClient.response = None
    monkeypatch.setattr(opensky_service.httpx, "AsyncClient", FakeAsyncClient)


def test_parses_states_and_skips_missing_coords():
    FakeAsyncClient.response = FakeResponse(
        200,
        {
            "states": [
                # Geçerli uçak
                ["4baa01", "THY101 ", None, None, None, 29.0, 41.0, 10000.0, 230.0, None, 180.0],
                # Boylam eksik -> atlanmalı
                ["4baa02", "PGT202", None, None, None, None, 41.0, 5000.0, 150.0, None, 90.0],
                # Callsign, irtifa, hız ve heading None -> varsayılan değerler gelmeli
                ["4baa03", None, None, None, None, 32.8, 39.9, None, None, None, None],
            ]
        },
    )

    planes = asyncio.run(opensky_service.fetch_live_airplanes())

    assert len(planes) == 2
    assert planes[0] == {
        "icao24": "4baa01",
        "callsign": "THY101",
        "longitude": 29.0,
        "latitude": 41.0,
        "altitude": 10000.0,
        "velocity": 230.0,
        "heading": 180.0,
    }
    assert planes[1]["callsign"] == "N/A"
    assert planes[1]["altitude"] == 0.0
    assert planes[1]["velocity"] == 0.0
    assert planes[1]["heading"] == 0.0


def test_cache_prevents_second_api_call():
    FakeAsyncClient.response = FakeResponse(
        200,
        {"states": [["4baa01", "THY101", None, None, None, 29.0, 41.0, 9000.0, 220.0, None, 90.0]]},
    )

    first = asyncio.run(opensky_service.fetch_live_airplanes())
    second = asyncio.run(opensky_service.fetch_live_airplanes())

    assert FakeAsyncClient.call_count == 1
    assert first == second


def test_api_error_returns_cached_data():
    opensky_service._cached_airplanes = [{"icao24": "cached1", "callsign": "OLD"}]
    opensky_service._last_fetch_time = 0.0  # TTL dolmuş gibi zorla istek attır
    FakeAsyncClient.should_raise = True

    result = asyncio.run(opensky_service.fetch_live_airplanes())

    assert result == [{"icao24": "cached1", "callsign": "OLD"}]
