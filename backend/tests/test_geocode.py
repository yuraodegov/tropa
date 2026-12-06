"""Geocoder fallback: Nominatim refuses cloud IPs at times, Photon takes over."""
import asyncio

import httpx
import pytest

from app.places import CityNotFound, GeocoderUnavailable, geocode_city

PHOTON_OK = {"features": [{"geometry": {"coordinates": [34.78, 32.08]},
                           "properties": {"name": "Tel Aviv-Yafo", "country": "Israel"}}]}


def _run(handler):
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            return await geocode_city(c, "Tel aviv")
    return asyncio.run(go())


def test_falls_back_to_photon_when_nominatim_blocks():
    def handler(request: httpx.Request) -> httpx.Response:
        if "nominatim" in request.url.host:
            return httpx.Response(629)  # what Render actually got
        return httpx.Response(200, json=PHOTON_OK)

    lat, lon, name = _run(handler)
    assert (lat, lon) == (32.08, 34.78)
    assert name == "Tel Aviv-Yafo, Israel"


def test_not_found_is_final_and_skips_fallback():
    hosts: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        hosts.append(request.url.host)
        return httpx.Response(200, json=[])  # Nominatim works, city unknown

    with pytest.raises(CityNotFound):
        _run(handler)
    assert hosts == ["nominatim.openstreetmap.org"]


def test_all_geocoders_down_gives_readable_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503)

    with pytest.raises(GeocoderUnavailable, match="nominatim -> HTTP 503; photon -> HTTP 503"):
        _run(handler)


def test_country_is_refused_with_its_name():
    from app.places import RegionTooLarge

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=[{"lat": "30.8", "lon": "34.8", "place_rank": 4,
                                          "addresstype": "country",
                                          "name": "Israel", "display_name": "Israel"}])

    with pytest.raises(RegionTooLarge) as err:
        _run(handler)
    assert err.value.name == "Israel"


def test_photon_country_is_refused_too():
    from app.places import RegionTooLarge

    def handler(request: httpx.Request) -> httpx.Response:
        if "nominatim" in request.url.host:
            return httpx.Response(629)
        return httpx.Response(200, json={"features": [{
            "geometry": {"coordinates": [5.3, 52.2]},
            "properties": {"name": "Nederland", "type": "country"}}]})

    with pytest.raises(RegionTooLarge):
        _run(handler)


@pytest.mark.parametrize("name", ["Київ", "თბილისი", "Berlin"])
def test_capital_city_regions_are_cities(name):
    """Kyiv, Tbilisi, Berlin are also first-level regions: rank 8, but type city."""
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=[{"lat": "50.45", "lon": "30.52", "place_rank": 8,
                                          "addresstype": "city", "name": name,
                                          "display_name": name}])

    lat, lon, _ = _run(handler)
    assert (lat, lon) == (50.45, 30.52)


def test_city_that_is_also_a_region_is_a_city():
    """Moscow: Nominatim's first answer is the federal subject (a "state"). Bug from the phone."""
    asked = []

    def handler(request: httpx.Request) -> httpx.Response:
        asked.append(request.url.params.get("featureType"))
        if request.url.params.get("featureType") == "city":
            return httpx.Response(200, json=[{"lat": "55.75", "lon": "37.62", "addresstype": "city",
                                              "name": "Москва", "display_name": "Москва, Россия"}])
        return httpx.Response(200, json=[{"lat": "55.48", "lon": "37.30", "addresstype": "state",
                                          "name": "Москва", "display_name": "Москва, Россия"}])

    lat, lon, _ = _run(handler)
    assert (lat, lon) == (55.75, 37.62) and asked == [None, "city"]
