# Tropa — AI city walk planner (working name)

Tell the app a city, number of days and interests — get a day-by-day walking
route on a map: sights, cafes, restaurants, in a sensible order.

## Core idea (anti-hallucination)

The LLM never invents places. The pipeline is:

1. **Real places first** — geocode the city (Nominatim), pull real POIs (Overpass / OpenStreetMap).
2. **Planner only picks and orders** — an LLM (Gemini or Claude) gets the candidate
   list with IDs and must return a plan that references those IDs only (forced
   tool/function call = strict JSON). Without a key, a rule-based planner does it in code.
3. **Server validates** — unknown IDs are dropped, distances are computed by code, not by the LLM.

## Architecture

```
Android app (Kotlin + Compose + map)
        │  HTTPS, JSON
        ▼
Backend (Python FastAPI)  ── holds all API keys, never in the APK
   ├── places.py   Nominatim/Photon geocoding; combines the sources below
   ├── wikidata_sights.py  sights + fame + names from Wikidata SPARQL
   │                (Overpass: food only, or everything as a fallback)
   ├── placeinfo.py  photo + description from Wikipedia (GET /place-info)
   ├── cache.py    JSON file cache (backend/cache/, 7 days) for the slow free APIs
   ├── planners/   PLANNER=rule|gemini|claude → ordered days
   │     ├── base.py    interface, shared prompt, output validation
   │     ├── rule.py    clustering + nearest neighbour (free, offline)
   │     ├── gemini.py  Gemini REST, function calling (free tier)
   │     └── claude.py  Claude tool use (paid)
   └── geo.py      distances, walking time
```

## Stack decisions (MVP)

| Part      | Choice                       | Why                                              |
|-----------|------------------------------|--------------------------------------------------|
| Places    | OpenStreetMap (Overpass)     | Free, no key, data may be stored/cached          |
| Fame      | Wikidata sitelinks           | Free; Wikipedia editions count ≈ how famous      |
| Planner   | rule → Gemini free → Claude  | Free first; switch with PLANNER in `.env`        |
| Backend   | Python FastAPI               | Fast to write, easy to test locally with curl    |
| Routing   | Straight-line + walk factor  | Good enough for MVP; real routing in phase 4     |
| Android   | Kotlin + Compose + MapLibre  | Same stack as Sortes; MapLibre fits OSM data     |
| Map tiles | OpenFreeMap (liberty style)  | Free vector tiles from OSM, no key, no limits    |
| Hosting   | Render free web service      | No card; sleeps after 15 min idle, ~1 min wake   |
| Storage   | Plans saved on the phone     | Plan at home, use in the city without the server |

Known MVP weakness: OSM has no ratings/reviews, so restaurant picks are "real
but not curated". Phase 5 may add Foursquare/Google Places if this hurts.

## Phases

- [x] **Phase 1 — Backend core.** `POST /plan` returns a JSON itinerary. Tested with curl/Swagger.
- [x] **Phase 2 — Android skeleton.** Compose screen: city, days, interests → call backend → list of days. Demo mode works without a backend.
- [x] **Phase 3 — Map.** MapLibre + OpenFreeMap tiles (free, no key): numbered markers, dashed line per day; tap marker ↔ card.
- [ ] **Phase 4 — Real walking routes.** OSRM/GraphHopper for paths and times between stops.
- [ ] **Phase 5 — Polish.** Save trips (Room), offline cache, cost protection (daily cap), deploy, CI APK build.
- [ ] **Phase 6 — The "feature" (фишка).** To be chosen after using the MVP on a real walk.

## Run the backend locally (Windows, PowerShell)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env      # PLANNER=rule works without any key
python -m uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/docs — Swagger UI, try `POST /plan`.

```powershell
curl.exe -X POST http://127.0.0.1:8000/plan -H "Content-Type: application/json" `
  -d '{\"city\":\"Rome\",\"days\":2,\"interests\":[\"history\",\"food\"],\"lang\":\"ru\"}'
```

Tests: `pytest` (offline, no keys needed).

## Android app (`android/`)

Open the `android` folder (not the repo root) in Android Studio.
Command line: `cd android; .\gradlew.bat assembleDebug`. Gradle JDK must be 17: Settings → Build, Execution, Deployment → Build Tools → Gradle → Gradle JDK.

Backend address is read from `android/local.properties` (not in git):

```
tropa.backendUrl=http://10.0.2.2:8000        # emulator -> this computer (default)
tropa.backendUrl=http://192.168.1.20:8000    # real phone on the same Wi-Fi -> laptop IP
```

For a real phone, start the backend on all interfaces:
`python -m uvicorn app.main:app --host 0.0.0.0 --port 8000` and allow it in Windows Firewall.

CI: every push to `android/**` builds a debug APK — Actions tab → run → Artifacts → `tropa-debug-apk`.

## Deploy the backend (Render, free)

Architecture: the server is needed only while **planning** (usually at home).
Every built plan is saved on the phone and opens later without the server.

1. render.com → sign in with GitHub → **New → Blueprint** → pick `yuraodegov/tropa`.
2. Render reads `render.yaml`, asks for `USER_AGENT` → enter
   `TropaPlanner/0.1 (https://github.com/yuraodegov/tropa; <your e-mail>)`.
3. Wait for "Live", open `https://<service>.onrender.com/health`.
4. If the URL differs from `defaultBackendUrl` in `android/app/build.gradle.kts`, fix it there.

Free plan limits: sleeps after 15 min idle (first request ~1 min), disk is wiped on
restart (places cache is temporary), 750 instance hours per month.

## Web app (`backend/web/`)

The same server serves a web version (PWA): open the server address in any browser,
on the laptop or the phone. No build step: plain HTML + CSS + JavaScript,
MapLibre GL JS from a CDN, OpenFreeMap tiles.

- Local: `python -m uvicorn app.main:app --reload --port 8000` → http://127.0.0.1:8000/
- Cloud: `https://<service>.onrender.com/`
- Phone: open the address in Chrome → menu → "Add to home screen" → opens like an app.
- Plans are saved in the browser (localStorage); "my location" needs HTTPS or localhost.
- After changing `index.html`/`style.css`/`app.js`, bump `CACHE` in `sw.js`
  so installed copies pick up the new files.

## Seed cities (`backend/seed/`)

The free OSM services often refuse requests from Render's shared IPs, and Render's
disk is wiped on restart. Cities you will need (cruise ports, trips) can be fetched
once on your laptop and committed:

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
python -m app.seed Rome Barcelona Marseille "Tel Aviv"
git add seed && git commit -m "Seed cities" && git push
```

A seeded city is answered without Nominatim/Overpass. Re-run the command to refresh
a city (names typed before, e.g. "Рим", are kept).

## Docker (local stack: backend + Redis)

```powershell
docker compose up --build -d     # build the image and start both containers
docker compose ps                # both should be "healthy"
docker compose logs -f backend   # follow the backend log (Ctrl+C to stop following)
docker compose down              # stop (Redis data stays in the "redis-data" volume)
```

- `backend/Dockerfile`: two-stage build, runs as a non-root user, has a HEALTHCHECK on `/health`.
- With `REDIS_URL` set the cache lives in Redis (shared, survives app restarts);
  without it (Render, local dev) the cache is JSON files. A Redis outage falls back to files.
- Secrets come from `backend/.env` via `env_file`; `.dockerignore` keeps `.env` out of the image.
- Tests: `pip install -r backend/requirements-dev.txt` (pytest is not in the image).
