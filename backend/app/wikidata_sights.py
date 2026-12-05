"""Sights around a point from the Wikidata Query Service (SPARQL), in one request.

Why not Overpass for sights: the public Overpass servers are often overloaded in
the evening. Every sight we show needed a Wikidata id anyway, and one SPARQL
query returns the place, its coordinates, its fame (number of Wikipedia
editions = sitelinks) and its names in our languages.
"""
import logging

import httpx

from .models import Place

log = logging.getLogger("tropa")

WDQS_URL = "https://query.wikidata.org/sparql"
WDQS_TIMEOUT_S = 40
# Items with fewer Wikipedia editions are mostly obscure (a plaque, a shop)
MIN_SITELINKS = 2
MAX_RESULTS = 300

# Wikidata classes (P31 values) -> our categories. Anything else is a "sight".
MUSEUM_TYPES = {"Q33506", "Q207694", "Q1007870"}          # museum, art museum, art gallery
PARK_TYPES = {"Q22698", "Q22746", "Q1107656", "Q167346"}  # park, urban park, garden, botanical garden
VIEWPOINT_TYPES = {"Q6017969"}                             # scenic viewpoint

# Things with coordinates that are not places to visit on a walk
EXCLUDED_TYPES = (
    "Q79007 Q34442 Q1251403 "       # street, road, avenue... (visit a square, not a road)
    "Q928830 Q55488 Q4663385 "      # metro station, railway station, former railway station
    "Q3914 Q3918 Q1187811 Q16917 "  # school, university, college, hospital
    "Q27686 Q3917681 Q1021645 "     # hotel, embassy, office building
    "Q4830453 Q43229 Q783794 "      # business, organization, company
    "Q4022 Q23397 Q8502 Q12323 "    # river, lake, mountain, dam
    "Q1248784 Q483110 "             # airport, stadium
    "Q3024240 Q6256 Q3624078 Q7275 "  # historical country, country, sovereign state, state
    "Q1048835 Q15642541 "           # political territorial entity, human-geographic territorial entity
    "Q5503 Q249556"                 # rapid transit (metro system), railway company
)

QUERY = """
SELECT ?item ?coord ?sitelinks
       (GROUP_CONCAT(DISTINCT STRAFTER(STR(?type), "entity/"); separator=" ") AS ?types)
       (SAMPLE(?en) AS ?nameEn) (SAMPLE(?ru) AS ?nameRu) (SAMPLE(?he) AS ?nameHe)
WHERE {{
  SERVICE wikibase:around {{
    ?item wdt:P625 ?coord .
    bd:serviceParam wikibase:center "Point({lon} {lat})"^^geo:wktLiteral ;
                    wikibase:radius "{radius_km}" .
  }}
  ?item wikibase:sitelinks ?sitelinks .
  FILTER(?sitelinks >= {min_sitelinks})
  # Has a population = a city, district or country, not a sight
  FILTER NOT EXISTS {{ ?item wdt:P1082 [] }}
  # Has a connecting line = a station
  FILTER NOT EXISTS {{ ?item wdt:P81 [] }}
  # Head of state / head of government / official language = a state (e.g. Holy See)
  FILTER NOT EXISTS {{ ?item wdt:P35 [] }}
  FILTER NOT EXISTS {{ ?item wdt:P6 [] }}
  FILTER NOT EXISTS {{ ?item wdt:P37 [] }}
  # Industry / headquarters = a company or agency (e.g. Belarusian Railway);
  # number of stations = a metro or tram system. Their point is an office.
  FILTER NOT EXISTS {{ ?item wdt:P452 [] }}
  FILTER NOT EXISTS {{ ?item wdt:P159 [] }}
  FILTER NOT EXISTS {{ ?item wdt:P1103 [] }}
  FILTER NOT EXISTS {{ ?item wdt:P31 ?bad . VALUES ?bad {{ {excluded} }} }}
  OPTIONAL {{ ?item wdt:P31 ?type }}
  OPTIONAL {{ ?item rdfs:label ?en FILTER(LANG(?en) = "en") }}
  OPTIONAL {{ ?item rdfs:label ?ru FILTER(LANG(?ru) = "ru") }}
  OPTIONAL {{ ?item rdfs:label ?he FILTER(LANG(?he) = "he") }}
}}
GROUP BY ?item ?coord ?sitelinks
ORDER BY DESC(?sitelinks)
LIMIT {limit}
"""


class SightsUnavailable(Exception):
    """The Wikidata Query Service did not answer usefully."""


def build_query(lat: float, lon: float, radius_m: int) -> str:
    excluded = " ".join(f"wd:{q}" for q in EXCLUDED_TYPES.split())
    return QUERY.format(lat=lat, lon=lon, radius_km=radius_m / 1000, min_sitelinks=MIN_SITELINKS,
                        excluded=excluded, limit=MAX_RESULTS)


def category_for(types: set[str]) -> str:
    if types & MUSEUM_TYPES:
        return "museum"
    if types & PARK_TYPES:
        return "park"
    if types & VIEWPOINT_TYPES:
        return "viewpoint"
    return "sight"


def parse_point(wkt: str) -> tuple[float, float]:
    """'Point(12.4922 41.8902)' -> (lat, lon). WKT order is lon first."""
    lon, lat = wkt.strip().removeprefix("Point(").removesuffix(")").split()
    return float(lat), float(lon)


def parse_bindings(bindings: list[dict]) -> list[Place]:
    places: list[Place] = []
    seen: set[str] = set()
    for b in bindings:
        try:
            qid = b["item"]["value"].rsplit("/", 1)[-1]
            lat, lon = parse_point(b["coord"]["value"])
            sitelinks = int(b["sitelinks"]["value"])
        except (KeyError, ValueError):
            continue  # odd row (e.g. coordinates on another globe): skip it
        if qid in seen:  # an item with two coordinates comes back twice
            continue
        names = {lang: b[f"name{lang.capitalize()}"]["value"]
                 for lang in ("en", "ru", "he") if f"name{lang.capitalize()}" in b}
        name = names.get("en") or names.get("ru") or names.get("he")
        if not name:
            continue
        seen.add(qid)
        types = set(b.get("types", {}).get("value", "").split())
        tags = {"wikidata": qid, **{f"name:{k}": v for k, v in names.items()}}
        places.append(Place(id=f"wd/{qid}", name=name, category=category_for(types),
                            lat=lat, lon=lon, tags=tags, popularity=sitelinks))
    return places


async def fetch_wikidata_sights(client: httpx.AsyncClient, lat: float, lon: float,
                                radius_m: int) -> list[Place]:
    try:
        resp = await client.get(
            WDQS_URL,
            params={"query": build_query(lat, lon, radius_m), "format": "json"},
            headers={"Accept": "application/sparql-results+json"},
            timeout=WDQS_TIMEOUT_S,
        )
        resp.raise_for_status()
        bindings = resp.json()["results"]["bindings"]
    except httpx.HTTPStatusError as e:
        raise SightsUnavailable(f"wikidata query -> HTTP {e.response.status_code}") from e
    except (httpx.TransportError, ValueError, KeyError) as e:
        raise SightsUnavailable(f"wikidata query -> {type(e).__name__}") from e
    return parse_bindings(bindings)
