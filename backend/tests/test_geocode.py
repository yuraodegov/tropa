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
