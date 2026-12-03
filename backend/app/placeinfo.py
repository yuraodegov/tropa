"""Photo + short description of a place from Wikipedia, found via its Wikidata id.

Free and legal: Wikipedia texts and Commons photos are CC BY-SA, the app shows
the credit line. Loaded only when the user opens a place card, then cached.
"""
import logging
import re
from urllib.parse import quote

import httpx

log = logging.getLogger("tropa")

WIKIDATA_URL = "https://www.wikidata.org/w/api.php"
SUMMARY_URL = "https://{lang}.wikipedia.org/api/rest_v1/page/summary/{title}"
# Commons serves a resized copy of any file by name; used when Wikipedia has no photo
COMMONS_FILE_URL = "https://commons.wikimedia.org/wiki/Special:FilePath/{file}?width=800"

QID_RE = re.compile(r"^Q\d{1,12}$")
# Article language fallback after the user's own one
FALLBACK_LANGS = ("en", "ru", "he", "it", "fr", "de", "es")


class NoInfo(Exception):
    """The place has no Wikipedia article and no photo."""


class InfoUnavailable(Exception):
    """Wikidata/Wikipedia did not answer."""


def pick_article(sitelinks: dict, lang: str) -> tuple[str, str] | None:
    """(wiki language, article title): user's language first, then common ones."""
    for code in (lang, *FALLBACK_LANGS):
        link = sitelinks.get(f"{code}wiki")
        if link and link.get("title"):
            return code, link["title"]
    return None


def commons_image(claims: dict) -> str | None:
    """URL of the Wikidata "image" (P18) photo, if the item has one."""
    try:
        file_name = claims["P18"][0]["mainsnak"]["datavalue"]["value"]
    except (KeyError, IndexError, TypeError):
        return None
    return COMMONS_FILE_URL.format(file=quote(file_name.replace(" ", "_")))


async def fetch_place_info(client: httpx.AsyncClient, qid: str, lang: str) -> dict:
    """Returns {title, extract, image, url, lang}. Raises NoInfo or InfoUnavailable."""
    try:
        resp = await client.get(WIKIDATA_URL, params={
            "action": "wbgetentities", "ids": qid, "props": "sitelinks|claims",
            "format": "json"}, timeout=15)
        resp.raise_for_status()
        entity = resp.json().get("entities", {}).get(qid, {})
    except (httpx.HTTPError, ValueError) as e:
        raise InfoUnavailable(f"wikidata: {type(e).__name__}") from e

    image = commons_image(entity.get("claims", {}))
    article = pick_article(entity.get("sitelinks", {}), lang)
    if article is None:
        if image is None:
            raise NoInfo(qid)
        return {"title": "", "extract": "", "image": image, "url": "", "lang": lang}

    wiki_lang, title = article
    try:
        resp = await client.get(SUMMARY_URL.format(
            lang=wiki_lang, title=quote(title.replace(" ", "_"), safe="")), timeout=15)
        resp.raise_for_status()
        summary = resp.json()
    except (httpx.HTTPError, ValueError) as e:
        # Text failed but the photo may still be there: better half a card than none
        if image:
            log.warning("wikipedia summary failed for %s: %s", qid, type(e).__name__)
            return {"title": title, "extract": "", "image": image, "url": "", "lang": wiki_lang}
        raise InfoUnavailable(f"wikipedia: {type(e).__name__}") from e

    return {
        "title": summary.get("title", title),
        "extract": summary.get("extract", ""),
        # Wikipedia's lead image first (chosen by editors), Wikidata photo second
        "image": (summary.get("thumbnail") or {}).get("source") or image or "",
        "url": ((summary.get("content_urls") or {}).get("mobile") or {}).get("page", ""),
        "lang": wiki_lang,
    }
