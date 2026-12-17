from types import SimpleNamespace #creating fake instances
import pytest
from shapely.geometry import Polygon
from geoalchemy2.shape import from_shape

from app.services.rule_engine import get_severity_level, evaluate_airspace_violations


# test_zones.json içindeki gerçek İncirlik 10. Tanker Üs Komutanlığı sınırları
INCIRLIK_COORDS = [
    (35.3908598, 37.0093428),
    (35.3924170, 36.9906887),
    (35.4299837, 36.9838476),
    (35.4478912, 37.0132285),
    (35.4157745, 37.0227088),
    (35.3908598, 37.0093428),
]


def make_zone(
    id=1,
    name="İncirlik 10. Tanker Üs Komutanlığı",
    zone_type="NO_FLY",
    min_alt=0,
    max_alt=15000,
    level=3,
    coords=INCIRLIK_COORDS,
):
    return SimpleNamespace(
        id=id,
        name=name,
        zone_type=zone_type,
        min_altitude=min_alt,
        max_altitude=max_alt,
        required_clearance_level=level,
        geom=from_shape(Polygon(coords), srid=4326),
    )


def make_plane(lon, lat, alt, icao24="abc123", callsign="TEST01"):
    return {
        "icao24": icao24,
        "callsign": callsign,
        "longitude": lon,
        "latitude": lat,
        "altitude": alt,
        "velocity": 220.0,
        "heading": 90.0,
    }


@pytest.mark.parametrize(
    "level,expected",
    [
        (4, "CRITICAL"),
        (3, "CRITICAL"),
        (2, "HIGH"),
        (1, "MEDIUM"),
        (0, "WARNING"),
    ],
)
def test_get_severity_level(level, expected):
    assert get_severity_level(level) == expected


def test_plane_inside_zone_is_violation():
    zone = make_zone(id=1, level=3)
    plane = make_plane(lon=35.42, lat=37.005, alt=5000)

    result = evaluate_airspace_violations([plane], [zone])

    assert result[0]["status"] == "VIOLATION"
    assert result[0]["is_violating"] is True
    assert result[0]["severity"] == "CRITICAL"
    assert result[0]["violated_zone_id"] == 1
    assert result[0]["violated_zone_name"] == zone.name


def test_plane_above_max_altitude_is_safe():
    zone = make_zone(min_alt=0, max_alt=15000)
    plane = make_plane(lon=35.42, lat=37.005, alt=16500)

    result = evaluate_airspace_violations([plane], [zone])

    assert result[0]["status"] == "SAFE"
    assert result[0]["is_violating"] is False
    assert result[0]["severity"] is None
    assert result[0]["violated_zone_id"] is None


@pytest.mark.parametrize("alt", [0, 15000])
def test_plane_at_exact_altitude_boundaries_is_violation(alt):
    zone = make_zone(min_alt=0, max_alt=15000)
    plane = make_plane(lon=35.42, lat=37.005, alt=alt)

    result = evaluate_airspace_violations([plane], [zone])

    assert result[0]["status"] == "VIOLATION"
    assert result[0]["is_violating"] is True


def test_plane_in_buffer_zone_is_risk():
    zone = make_zone(id=1, level=3)
    # Poligonun doğu kenarının dışında ama 0.05 derece tampon bölgenin içinde
    plane = make_plane(lon=35.47, lat=37.005, alt=5000)

    result = evaluate_airspace_violations([plane], [zone], buffer_distance=0.05)

    assert result[0]["status"] == "RISK"
    assert result[0]["is_violating"] is False
    assert result[0]["severity"] == "WARNING"
    assert result[0]["violated_zone_id"] is None
    assert result[0]["violated_zone_name"] == zone.name


def test_plane_in_buffer_above_max_altitude_is_safe():
    zone = make_zone(min_alt=0, max_alt=15000)
    plane = make_plane(lon=35.47, lat=37.005, alt=18000)

    result = evaluate_airspace_violations([plane], [zone], buffer_distance=0.05)

    assert result[0]["status"] == "SAFE"
    assert result[0]["is_violating"] is False


def test_plane_far_outside_is_safe():
    zone = make_zone()
    plane = make_plane(lon=29.0, lat=41.0, alt=5000)  # İstanbul civarı

    result = evaluate_airspace_violations([plane], [zone])

    assert result[0]["status"] == "SAFE"
    assert result[0]["is_violating"] is False


def test_overlapping_zones_pick_highest_clearance_level():
    low_zone = make_zone(id=1, name="Sivil Yaklaşma", zone_type="RESTRICTED", level=1)
    high_zone = make_zone(id=2, name="Askeri Üs", zone_type="NO_FLY", level=3)
    plane = make_plane(lon=35.42, lat=37.005, alt=5000)

    # Liste sırası ne olursa olsun yüksek seviyeli bölge seçilmeli
    res_low_first = evaluate_airspace_violations([plane], [low_zone, high_zone])
    res_high_first = evaluate_airspace_violations([plane], [high_zone, low_zone])

    assert res_low_first[0]["violated_zone_id"] == 2
    assert res_low_first[0]["severity"] == "CRITICAL"
    assert res_high_first[0]["violated_zone_id"] == 2
    assert res_high_first[0]["severity"] == "CRITICAL"


def test_empty_inputs():
    zone = make_zone()
    plane = make_plane(lon=35.42, lat=37.005, alt=5000)

    assert evaluate_airspace_violations([], [zone]) == []
    assert evaluate_airspace_violations([plane], [])[0]["status"] == "SAFE"
