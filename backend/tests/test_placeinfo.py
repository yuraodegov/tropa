"""Place card data: Wikidata -> Wikipedia summary, with fallbacks."""
import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient

import app.main as main
from app.placeinfo import NoInfo, fetch_place_info, pick_article

ENTITY = {"entities": {"Q10285": {
    "sitelinks": {"enwiki": {"title": "Colosseum"}, "ruwiki": {"title": "Колизей"}},
    "claims": {"P18": [{"mainsnak": {"datavalue": {"value": "Colosseo 2020.jpg"}}}]},
}}}
SUMMARY = {"title": "Колизей", "extract": "Амфитеатр в Риме.",
           "thumbnail": {"source": "https://upload.wikimedia.org/x/320px-Colosseo.jpg"},
           "content_urls": {"mobile": {"page": "https://ru.m.wikipedia.org/wiki/Колизей"}}}


def _run(handler, qid="Q10285", lang="ru"):
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            return await fetch_place_info(c, qid, lang)
    return asyncio.run(go())


def test_article_in_user_language():
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.host)
        if request.url.host == "www.wikidata.org":
            return httpx.Response(200, json=ENTITY)
        return httpx.Response(200, json=SUMMARY)

    info = _run(handler)
    assert seen == ["www.wikidata.org", "ru.wikipedia.org"]
    assert info["extract"] == "Амфитеатр в Риме." and info["lang"] == "ru"
    assert info["image"].startswith("https://upload.wikimedia.org/")


def test_language_fallback_order():
    links = {"itwiki": {"title": "Colosseo"}, "enwiki": {"title": "Colosseum"}}
    assert pick_article(links, "he") == ("en", "Colosseum")
    assert pick_article({}, "he") is None


def test_photo_only_when_no_article():
    entity = {"entities": {"Q1": {"sitelinks": {}, "claims": ENTITY["entities"]["Q10285"]["claims"]}}}
    info = _run(lambda r: httpx.Response(200, json=entity), qid="Q1")
    assert "Special:FilePath/Colosseo_2020.jpg" in info["image"] and info["extract"] == ""


def test_nothing_at_all_raises():
    with pytest.raises(NoInfo):
        _run(lambda r: httpx.Response(200, json={"entities": {"Q2": {}}}), qid="Q2")


def test_endpoint_validates_and_caches(monkeypatch, tmp_path):
    monkeypatch.setenv("CACHE_DIR", str(tmp_path))
    calls = 0

    async def fake(http, qid, lang):
        nonlocal calls
        calls += 1
        return {"title": "T", "extract": "E", "image": "", "url": "", "lang": lang}

    monkeypatch.setattr(main, "fetch_place_info", fake)
    c = TestClient(main.app)
    assert c.get("/place-info", params={"wikidata": "javascript:x"}).status_code == 422
    assert c.get("/place-info", params={"wikidata": "Q5", "lang": "ru"}).json()["extract"] == "E"
    c.get("/place-info", params={"wikidata": "Q5", "lang": "ru"})
    assert calls == 1  # second answer from cache
