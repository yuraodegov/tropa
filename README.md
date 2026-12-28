# Tropa — city walk planner

Tell the app a city, the number of days, how many hours you have and what you
like — get a day-by-day walking route on a map: the most famous sights first,
cafes and restaurants on the way, in an order that does not zigzag.
Coming from a cruise port or a hotel out of town? The trip there and back is
estimated and taken out of the time in the city.

- Web app (PWA): https://tropa-backend.onrender.com/ — works on a phone, "Add to Home Screen"
  (Settings → "How to use" shows the steps for iPhone and Android)
- Free to run: no paid API is needed (the default planner is plain code, no LLM)

## How a plan is built

`POST /plan` with `{"city": "Rome", "days": 1, "hours": 9, "start": "Civitavecchia", "interests": ["history", "food"]}`:

1. **Find the city.** Nominatim (OpenStreetMap geocoder), Photon as a fallback.
   Countries and regions are refused (`region_too_large`): a walk needs one center.
2. **Transfer (only if `start` is given).** The start point is geocoded, the drive
   to the city center comes from OSRM (free routing on OSM data). The plan reserves
   `drive × 1.3 + 15 min` each way (trains, waiting, traffic) plus 30 min before
   departure. What is left is the time for the city. Example: 9 h ashore, 65 min
   drive → 100 min each way → ~5.2 h for Rome. Less than 1.5 h left → `no_time_left`.
   There is no free worldwide timetable API, so the app links to Google Maps for
   the real trains and buses.
3. **Collect real places** in a 3 km circle (cached, see below):
   - sights from **Wikidata** (one SPARQL query): coordinates, names in ru/en/he and
     *fame* = number of Wikipedia language editions about the place. Streets,
     stations, hotels, states, companies and metro systems are filtered out;
   - restaurants and cafes from **Geoapify** (OSM data, free key), Overpass as a fallback.
4. **Rank.** `score = 1 + log2(1 + fame)`, ×2 for categories matching the interests
   (art → museums, nature → parks and viewpoints).
5. **Split the city into days.** Day 1 is seeded by the most famous sight, day 2 by the
   best sight at least 1.5 km away, and so on; every sight belongs to the closest seed.
6. **Fill each day in rating order.** Take №1, then №2, №3… while the day still fits
   `hours`: walking (straight line × 1.3, 4.8 km/h) + time at each place (museum 90 min,
   sight 30, park 30, viewpoint 15) + meals. A famous place 2 km away beats an obscure
   one next door. First only the day's own area, then leftovers from anywhere.
7. **Order the walk.** Nearest neighbour, then 2-opt (reverse a piece of the path while
   that makes it shorter) — no crossings, no going back and forth.
8. **Meals by length of the day.** 8 h+: breakfast, lunch, coffee, dinner; 6 h: lunch,
   coffee, dinner; 4 h: lunch and coffee. Each meal is the place with the smallest
   detour between the two stops it sits between (≤ 800 m). Only "food" selected →
   a food walk instead: breakfast, one sight, lunch, dessert, dinner on a food street.
9. **Validate and measure.** Unknown ids are dropped, walking distances and minutes
   are computed by code.

### Where you stay: a hotel in town

"Coming from" (`start`) is looked up **near the city first** (Nominatim `viewbox` ±0.5°,
Photon location bias), then anywhere. Then:

- **≤ 4 km from the center** — it is where you stay: every day starts at it (`base/start`,
  category `start`, 🏨) and, with `return_to_start`, ends there (`base/end`). The rule planner
  turns each day's walk so it begins at the end closer to the hotel; for LLM planners the
  stops are added afterwards. Walking to the center and back comes out of the hours.
- **farther** — a transfer (port, station, hotel out of town), as before.

### Adding a place: any way you have it

"＋ Place" takes a name or an address (city list, then the map), and also:
- **Google Maps / Apple Maps links** — the place point `!3d…!4d…`, `?q=lat,lon`, `ll=`, `@lat,lon`;
  short links (`maps.app.goo.gl/…`, `maps.apple/p/…`) are followed by `GET /resolve-link`
  (only map hosts; Google's cookie-consent page is skipped via its `continue` parameter);
  a link with only a name searches that name;
- **coordinates** `37.9715, 23.7257`;
- **📍 Where I am now** (GPS) and **🗺 Pick on the map** (tap the spot).
Such points are category `custom` (📍) and never name the day. A website link gets a hint on
how to copy a map link instead.

### Walk guidance (works offline)

When a plan is built, every day gets **real walking paths and turns** between its stops
(`backend/app/walking.py`): one request per day with all stops as waypoints to the
community FOSSGIS OSRM server, foot profile (`WALK_ROUTING_URL`, default
`https://routing.openstreetmap.de/routed-foot`). Each stop stores `path` ([[lon, lat], …],
simplified to ~3 m) and `steps` (turn type, modifier, street, point) from the previous stop;
`walk_from_prev_m/min` become the real distance. Cached 30 days per set of stops.
Routing down: straight lines as before, warning `paths_unavailable`. `WALK_PATHS=0` turns
the lookup off (tests do).

Free routing servers often refuse cloud IPs (Render), so the **phone fills the gaps**:
when a plan without paths is opened online (refused on the server, or saved before paths
existed), `app.js` asks the same OSRM server itself and saves the paths into the plan.
While guiding online it also draws a **live path** (blue) from where you stand to the next
stop and asks again when you leave it (at most every 20 s) — re-routing like Google Maps.
Offline the saved paths and the direction to the stop guide you.

Tap the map (or ⛶) for a **full-screen map**; guiding always runs full screen with a turn
bar on top and a thin stop bar at the bottom.

In the city "🧭 Guide me" uses only what is on the phone — the saved plan, the offline map
and the GPS (no internet needed for any of them):
- the blue dot follows you; the panel says the next turn ("In 80 m — turn left onto …"),
  what is left to the stop and the minutes; the arrow points along the path ahead;
- within 30 m of a stop: "You're there", next stop; ⏭ skips a stop;
- more than 45 m off the path: direction (N/NE/…) and distance to the stop — no re-routing
  offline, that needs a routing engine on the phone (OsmAnd, Organic Maps);
- the screen is kept on (Wake Lock) while guiding.

### Shopping

The "Shopping" interest asks for places to shop, fetched only for such plans and cached on
their own (`shops_v1_<lat>_<lon>`, 7 days; `backend/app/shopping.py`):

- **Stops**: malls, department stores, markets, souvenir shops — Geoapify
  (`commercial.shopping_mall`, `.department_store`, `.marketplace`, `.gift_and_souvenir`),
  Overpass (`shop=mall|department_store|gift`, `amenity=marketplace`) as the fallback.
- **Shopping streets**: no reliable class for them in Wikidata or OSM, so they come from the
  data: the streets with at least 8 clothing, shoe, jewellery and souvenir shops (Geoapify
  gives every shop its street); the point is the middle of the busy part.
- **With other interests**: 1 shopping stop a day (4–7 h) or 2 of different kinds (7 h+),
  inserted where they add the least walking (≤ 1.5 km off the way); their time is kept free
  when the day is filled with sights.
- **Shopping alone** (Food allowed): a shopping walk — the best shopping area of the day,
  up to 5 shops around it, one famous sight nearby, meals only with Food.
- Shops down: the plan is built anyway, with the warning `shops_unavailable`.

### Your own places: pin, remove, rebuild

On the plan screen "＋ Place" opens a search (`GET /search-place?q=&city=&lat=&lon=&lang=`):

1. **The city's own places first**: the candidates of step 3, matched by name in any
   language, case and accents ignored ("колизей", "Colosseo", "קולוסיאום"). They have
   fame, photo and description.
2. **Then any named place on the map**: Photon (OSM) with a bias to the city center,
   only results within 30 km. Shops, markets, a specific café — anything with a name.
   Cached for 7 days per city + query.

Picked places go back to `POST /plan` as `pinned: [{day, place}]`; a stop removed from
the route goes as `excluded: [id]`. The rule planner then:

- puts each day's pinned places into that day first and centres the day on them;
- keeps them even if they alone take longer than `hours` (warning `pinned_over_time`);
- fills the rest of the day in rating order (steps 6–8) within the time that is left;
- never offers a pinned restaurant again as a meal elsewhere.

Every plan answer carries `request` (what it was built from, hours before transfers),
so the app can rebuild any saved plan with one more pin or different hours.
LLM planners get the pins as "required stops" in the prompt.

### LLM planners (optional) and why they cannot invent places

`PLANNER=gemini|claude` sends the candidate list *with ids* to an LLM and forces a
tool/function call: the model may only pick and order those ids. Step 9 drops anything
else. The default `PLANNER=rule` (steps 4–8) needs no key and costs nothing.

## Architecture

```
Browser / phone (PWA)         Android app (paused: the phone can't install APKs)
        │  HTTPS, JSON
        ▼
Backend: Python FastAPI (backend/app)
   ├── main.py             /plan, /search-place, /place-info, /health, serves the web app
   ├── places.py           geocoding; combines the place sources, fallbacks
   ├── wikidata_sights.py  sights + fame + names (Wikidata SPARQL)
   ├── geoapify_food.py    restaurants and cafes (Geoapify Places API)
   ├── shopping.py         malls, markets, souvenirs, shopping streets (Geoapify/Overpass)
   ├── walking.py          street paths + turns between stops (OSRM foot), for offline guidance
   ├── transfer.py         start point → city: OSRM drive time, time left
   ├── placeinfo.py        photo + description for the place card (Wikipedia)
   ├── cache.py            Redis if REDIS_URL is set, else JSON files
   ├── seed.py             cities fetched in advance and kept in git
   ├── geo.py              distances, walking time
   └── planners/
         ├── rule.py       steps 4–8 above (default, free)
         ├── gemini.py     Gemini function calling (free tier)
         └── claude.py     Claude tool use (paid)
```

## Stack

| Part      | Choice                          | Why                                                   |
|-----------|---------------------------------|-------------------------------------------------------|
| Sights    | Wikidata SPARQL                 | Free; fame = Wikipedia editions; names in 3 languages |
| Food      | Geoapify → Overpass             | OSM data; Overpass alone is overloaded in the evening |
| Shops     | Geoapify → Overpass             | Same key; shopping streets found from shop density   |
| Walk paths| FOSSGIS OSRM (foot)             | Free; paths + turns saved in the plan for offline use |
| Transfer  | OSRM public server              | Free driving time; Google Maps link for transit       |
| Planner   | rule → Gemini → Claude          | Free first; switch with `PLANNER`                     |
| Backend   | Python FastAPI                  | Small, async, easy to test                            |
| Cache     | Redis (Docker/K8s) or JSON files| Shared between replicas; files on Render free plan    |
| Web       | Plain HTML/CSS/JS + MapLibre GL | No build step; PWA works offline for saved plans      |
| Map tiles | OpenFreeMap                     | Free vector tiles, no key                             |
| Hosting   | Render free web service         | No card; sleeps after 15 min idle                     |

## Caching: why the second request is instant

Free APIs are slow (Wikidata 2–5 s) and sometimes down. Results are cached by key:

| Key                         | What                         | Kept                        |
|-----------------------------|------------------------------|-----------------------------|
| `geo_v2_<city>`             | city coordinates             | 7 days                      |
| `places_v6_<lat>_<lon>`     | sights + food of a city      | 7 days; older copy used if the APIs are down |
| `geo_any_v1_<start>`, `drive_v1_…` | start point, drive time | 7 / 30 days                 |
| `info_v1_<qid>_<lang>`      | Wikipedia photo + text       | 30 days                     |

Bump `PLACES_CACHE_VERSION` in `main.py` when the place query or ranking changes.
Only complete answers are cached (no food or no fame data = try again next time).
A Redis outage falls back to files: caching must never break planning.

## Run the backend locally (Windows, PowerShell)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
copy .env.example .env      # PLANNER=rule works without any key; add GEOAPIFY_API_KEY for food
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

http://127.0.0.1:8000/ — the web app, http://127.0.0.1:8000/docs — Swagger UI.
Tests (offline, no keys): `.\.venv\Scripts\python.exe -P -m pytest -q`
(`-P` = imports exactly like CI; Smart App Control blocks `.venv\Scripts\pytest.exe`).
Lint like CI: `.\.venv\Scripts\python.exe -m pylint app --fail-under=9.5`

## Web app (`backend/web/`)

Plain HTML + CSS + JavaScript served by the same FastAPI app: one address for the
API and the site. Plans are saved in the browser (localStorage) and open later
without the server — plan at home, walk with the phone.

**Offline maps.** On a plan screen "Download map" saves the map of the route's area
(zoom 10–14, ~1 km around the stops) in the phone's Cache Storage: up to 10 maps, the
oldest is removed when an 11th is downloaded. OpenFreeMap allows offline downloads of
≤ 3000 files / ≤ 50 MB, ≤ 4 parallel requests, with an app User-Agent — a browser cannot
set that header, so files go through `GET /map-proxy?u=…` (only `tiles.openfreemap.org`).
The map reads OpenFreeMap through a `tropa://` protocol handler: tiles from the saved copy
first, style and TileJSON from the network first (weekly map updates).

**Look.** Settings: dark / light / system theme, 5 accent colours, normal / large text
(saved in localStorage, applied by a small script in `<head>` before the first paint).

**Guide and sharing.** Settings → "How to use": install on iPhone (Safari → Share → Add to
Home Screen) and Android (Chrome → ⋮ → Install app), then how to build, change and use a
route; ru / en / he (texts in `GUIDE` in `app.js`). "📤 Share the app" (settings and the
bottom of the form) opens the phone's share menu with a ready text and the link; where
there is no share menu (most computers) the link is copied.

After changing `index.html` / `style.css` / `app.js`:
1. bump `?v=` on the `<link>`/`<script>` in `index.html`;
2. bump `CACHE` in `sw.js`.

Why: Safari once served an old `app.js` with a new `index.html` and the page came
up blank. Now shell files are sent with `Cache-Control: no-cache` and versioned names.

## Seed cities (`backend/seed/`)

Free OSM services sometimes refuse Render's shared IPs. Cities you will surely need
(cruise ports) can be fetched once on the laptop and committed:

```powershell
cd backend
.\.venv\Scripts\python.exe -m app.seed Rome Barcelona Marseille "Tel Aviv"
```

A seeded city is answered without Nominatim, Wikidata or Geoapify.

## DevOps

### Docker (`backend/Dockerfile`, `docker-compose.yml`)

- Two-stage build: stage 1 builds wheels, stage 2 only installs them — no compilers in the image.
- Runs as a non-root user (uid 10001), `HEALTHCHECK` on `/health`, port from `$PORT`.
- `.dockerignore` keeps `.env`, `.venv`, tests and caches out of the image.
- Compose: backend + Redis (`redis:7-alpine`, append-only file on a volume);
  the backend starts only after Redis answers `PING`.

```powershell
docker compose up --build -d     # build and start both containers
docker compose ps                # both "healthy"
docker compose logs -f backend   # follow the log
docker compose down              # stop; Redis data stays in the volume
```

### Branches, CI and CD — see [docs/WORKFLOW.md](docs/WORKFLOW.md)

`main` is protected: changes arrive only as pull requests from `feature/*`, `fix/*`, `deploy/*`.

| Workflow | When | What |
|---|---|---|
| `ci.yml` | every push to a non-main branch | pylint (≥ 9.5/10) → pytest → `helm lint` → Docker build → smoke test → Trivy |
| `cd.yml` | merge of a PR into `main` | image `yuraodegov/tropa-backend:sha-<commit>` + `:latest`, chart `oci://registry-1.docker.io/yuraodegov/tropa` → Docker Hub |

- Trivy fails the build on CRITICAL vulnerabilities that already have a fix.
- Secret: `DOCKERHUB_TOKEN` (Docker Hub access token, Read & Write) in repo Settings → Secrets.
- A chart version is published once: bump `version` in `helm/tropa/Chart.yaml` to publish changes.

### Helm chart (`helm/tropa/`)

| Template | What it creates |
|---|---|
| `backend.yaml` | Deployment (2 replicas) + ClusterIP Service |
| `redis.yaml` | Redis **StatefulSet** with its own 1 Gi disk (PVC) + headless Service (`redis.enabled`) |
| `configmap.yaml` | `PLANNER` and other `backend.config` values; `REDIS_URL` added automatically |
| `ingress.yaml` | optional, `ingress.enabled: false` by default |

Backend Deployment details:
- image tag from `values.yaml` (`sha-…` from CD), never `latest`;
- probes: **startup** (up to 30 s to boot), **readiness** (only ready pods get traffic),
  **liveness** (a stuck pod is restarted) — all on `/health`;
- rolling update with `maxUnavailable: 0`; a changed ConfigMap restarts pods (checksum annotation);
- security: non-root, read-only root filesystem, all capabilities dropped,
  writable `emptyDir` only for `/tmp` and the file-cache fallback;
- API keys come from the Secret `tropa-secrets` (`backend.existingSecret`), created from `.env`,
  never committed. With duplicate keys the ConfigMap wins (it is listed last in `envFrom`).

Install by hand (without ArgoCD):
```powershell
kubectl create namespace tropa
kubectl create secret generic tropa-secrets -n tropa --from-env-file=backend/.env
helm install tropa helm/tropa -n tropa          # or: oci://registry-1.docker.io/yuraodegov/tropa
kubectl port-forward -n tropa svc/tropa-backend 8080:80   # http://localhost:8080
```

### GitOps with ArgoCD (`argocd/application.yaml`)

ArgoCD follows `helm/tropa` on `main`: automated sync, `selfHeal` (manual kubectl changes are
reverted), `prune` (removed resources are deleted), namespace created automatically.
Deploy = PR that changes `backend.image.tag`; rollback = revert that PR.

### Next

- [ ] Prometheus + Grafana: request times, external API failures, cache hit rate
- [ ] Ingress controller instead of `port-forward`

## Deploy on Render (free)

1. render.com → sign in with GitHub → **New → Blueprint** → `yuraodegov/tropa`.
2. `render.yaml` asks for `USER_AGENT` (`TropaPlanner/0.1 (<repo>; <e-mail>)` — Wikidata
   refuses requests without contact info) and `GEOAPIFY_API_KEY`.
3. Wait for "Live", open `/health`. Every push to `main` redeploys.

Free plan: sleeps after 15 min idle (first request ~1 min), disk wiped on restart
(file cache is temporary, seeds are not), 750 hours per month.

## Android app (`android/`)

Kotlin + Compose + MapLibre; same backend. Paused while development goes on in the
web app. Open the `android` folder in Android Studio (Gradle JDK 17).
CI builds a debug APK on every push to `android/**` (Actions → Artifacts).

## Roadmap

- [x] Backend core, rule planner, LLM planners behind a switch
- [x] Map, place cards (photo + Wikipedia text), ru/en/he with RTL
- [x] Wikidata sights + Geoapify food, cache, seeds, Render deploy
- [x] Rating-first days within a time budget, transfer from a port
- [x] Docker, CI/CD with Trivy, Kubernetes, Helm, ArgoCD
- [ ] Real walking paths between stops (OpenRouteService)
- [ ] Multi-city trips (a cruise: one plan per port)
- [ ] Nicer UI: city photo, globe

## Data and credits

OpenStreetMap (ODbL), Wikidata (CC0), Wikipedia (CC BY-SA), Geoapify
("Powered by Geoapify" link shown in the app), OSRM, OpenFreeMap.
