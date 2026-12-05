# Tropa — city walk planner

Tell the app a city, the number of days, how many hours you have and what you
like — get a day-by-day walking route on a map: the most famous sights first,
cafes and restaurants on the way, in an order that does not zigzag.
Coming from a cruise port or a hotel out of town? The trip there and back is
estimated and taken out of the time in the city.

- Web app (PWA): https://tropa-backend.onrender.com/ — works on a phone, "Add to Home Screen"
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
   ├── main.py             /plan, /place-info, /health, serves the web app
   ├── places.py           geocoding; combines the place sources, fallbacks
   ├── wikidata_sights.py  sights + fame + names (Wikidata SPARQL)
   ├── geoapify_food.py    restaurants and cafes (Geoapify Places API)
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

## Web app (`backend/web/`)

Plain HTML + CSS + JavaScript served by the same FastAPI app: one address for the
API and the site. Plans are saved in the browser (localStorage) and open later
without the server — plan at home, walk with the phone.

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

### CI/CD (`.github/workflows/backend-ci.yml`)

```
push → test (pytest) → build image → smoke test (/health) → Trivy scan → push to Docker Hub
```

- Every branch and PR runs everything except the push; only `main` pushes.
- Tags: `yuraodegov/tropa-backend:sha-<commit>` and `:latest`. Deploy the `sha-` tag:
  it always points to one exact commit, and a rollback is just an older tag.
- Trivy fails the build on CRITICAL vulnerabilities that already have a fix.
- Secret: `DOCKERHUB_TOKEN` (Docker Hub access token, Read & Write) in repo Settings → Secrets.
- Runs only when `backend/**` or the workflow changes (a `k8s/` change builds nothing).

### Kubernetes (`k8s/`, tested on Docker Desktop)

| File              | What it does                                                         |
|-------------------|----------------------------------------------------------------------|
| `namespace.yaml`  | everything lives in namespace `tropa`                                |
| `configmap.yaml`  | non-secret settings: `PLANNER`, `REDIS_URL=redis://redis:6379/0`     |
| `redis.yaml`      | Redis **StatefulSet** with its own 1 Gi disk (PVC) + headless Service |
| `backend.yaml`    | Deployment (2 replicas) + ClusterIP Service on port 80               |
| `kustomization.yaml` | `kubectl apply -k k8s` applies all of the above                   |

Backend Deployment details:
- image pinned to a CI tag (`sha-…`), never `latest`;
- probes: **startup** (up to 30 s to boot), **readiness** (only ready pods get traffic),
  **liveness** (a stuck pod is restarted) — all on `/health`;
- rolling update with `maxUnavailable: 0`: two ready pods at all times;
- security: non-root, read-only root filesystem, all capabilities dropped,
  writable `emptyDir` only for `/tmp` and the file-cache fallback;
- secrets (`GEOAPIFY_API_KEY`, `USER_AGENT`) come from a Secret created from `.env`,
  never committed. With duplicate keys the ConfigMap wins (it is listed last in `envFrom`).

```powershell
kubectl apply -f k8s/namespace.yaml
kubectl create secret generic tropa-secrets -n tropa --from-env-file=backend/.env
kubectl apply -k k8s
kubectl get pods -n tropa -w                               # wait for 1/1 Running
kubectl port-forward -n tropa svc/tropa-backend 8080:80    # http://localhost:8080
```

Checked by hand:
- delete both backend pods → the Deployment recreates them;
- delete `redis-0` → the StatefulSet brings back `redis-0` with the same disk, cache keys survive;
- `kubectl exec -n tropa redis-0 -- redis-cli keys "tropa:*"` shows the shared cache.

New version: change the `sha-…` tag in `k8s/backend.yaml` to the one CI pushed, then
`kubectl apply -k k8s` (ArgoCD will do this step later).

### Next

- [ ] Helm chart (values per environment) + Ingress instead of `port-forward`
- [ ] ArgoCD: the cluster follows the chart in git (GitOps)
- [ ] Prometheus + Grafana: request times, external API failures, cache hit rate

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
- [x] Docker, CI/CD with Trivy, Kubernetes
- [ ] Real walking paths between stops (OpenRouteService)
- [ ] Multi-city trips (a cruise: one plan per port)
- [ ] Nicer UI: city photo, globe

## Data and credits

OpenStreetMap (ODbL), Wikidata (CC0), Wikipedia (CC BY-SA), Geoapify
("Powered by Geoapify" link shown in the app), OSRM, OpenFreeMap.
