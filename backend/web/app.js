// Tropa web client. Same screens as the Android app: form -> loading -> plan (map + list).
// Plain JavaScript, no build step: edit, refresh the browser, done.
"use strict";

// ---------------------------------------------------------------------------
// Config
// ---------------------------------------------------------------------------

// Same server that serves this page, so no address to configure
const API_PLAN = "/plan";
const DEMO_URL = "/demo_plan_rome.json";
// OpenFreeMap: free vector tiles from OSM, no key (same style as Android)
const MAP_STYLE = "https://tiles.openfreemap.org/styles/liberty";
const STORE_KEY = "tropa.plans.v1";
// First request for a new city can take minutes (server wake-up + Overpass)
const REQUEST_TIMEOUT_MS = 6 * 60 * 1000;

// Same walking model as backend/app/geo.py, so numbers match the server's
const WALK_DETOUR_FACTOR = 1.3;
const WALK_SPEED_M_PER_MIN = 80;

const COLOR_SIGHT = "#2E7D32";
const COLOR_FOOD = "#E65100";

// key = word the backend understands (INTEREST_CATEGORIES in rule.py)
const INTERESTS = [
  ["history", "История"], ["art", "Искусство"], ["food", "Еда"],
  ["nature", "Природа"], ["views", "Виды"],
];

const CATEGORY = {
  sight: ["🏛", "Достопримечательность"], museum: ["🖼", "Музей"],
  viewpoint: ["🔭", "Смотровая точка"], park: ["🌳", "Парк"],
  restaurant: ["🍝", "Ресторан"], cafe: ["☕", "Кафе"],
};

// ---------------------------------------------------------------------------
// Small helpers
// ---------------------------------------------------------------------------

const $ = (id) => document.getElementById(id);

/** Create an element. Text always goes through textContent: names come from OSM, never as HTML. */
function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

const isFood = (place) => place.category === "restaurant" || place.category === "cafe";

function haversineM(lat1, lon1, lat2, lon2) {
  const R = 6371000, rad = Math.PI / 180;
  const dp = (lat2 - lat1) * rad, dl = (lon2 - lon1) * rad;
  const a = Math.sin(dp / 2) ** 2 +
            Math.cos(lat1 * rad) * Math.cos(lat2 * rad) * Math.sin(dl / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(a));
}

function walkEstimate(lat1, lon1, lat2, lon2) {
  const meters = haversineM(lat1, lon1, lat2, lon2) * WALK_DETOUR_FACTOR;
  return { meters: Math.round(meters), minutes: Math.max(1, Math.round(meters / WALK_SPEED_M_PER_MIN)) };
}

function formatDistance(m) {
  return m < 1000 ? `${m} м` : `${(m / 1000).toFixed(1)} км`;
}

/** Google Maps directions link. Without origin it starts from the phone's location. */
function directionsUrl(place, mode = "walking") {
  const p = new URLSearchParams({
    api: "1", destination: `${place.lat},${place.lon}`, travelmode: mode,
  });
  return `https://www.google.com/maps/dir/?${p}`;
}

// ---------------------------------------------------------------------------
// Saved plans (browser storage). Planned at home, opened in the city without the server.
// ---------------------------------------------------------------------------

const store = {
  list() {
    try {
      return JSON.parse(localStorage.getItem(STORE_KEY) || "[]");
    } catch {
      return []; // storage blocked (private mode) or broken JSON: just no saved plans
    }
  },
  write(plans) {
    try { localStorage.setItem(STORE_KEY, JSON.stringify(plans)); } catch { /* full/blocked */ }
  },
  save(plan) {
    const id = (crypto.randomUUID && crypto.randomUUID()) || String(Date.now());
    const plans = [{ id, savedAt: Date.now(), plan }, ...this.list()];
    this.write(plans);
  },
  remove(id) {
    this.write(this.list().filter((p) => p.id !== id));
  },
};

// ---------------------------------------------------------------------------
// State + view switching
// ---------------------------------------------------------------------------

const state = {
  interests: new Set(["history", "food"]),
  plan: null,
  isDemo: false,
  dayIndex: 0,
  focused: null,      // index of the highlighted stop in the current day
  myPos: null,        // {lat, lon} from geolocation, null until the user allows it
  abort: null,        // AbortController of the running request
};

const VIEWS = ["form", "loading", "error", "plan"];

function show(view) {
  for (const v of VIEWS) $(`view-${v}`).hidden = v !== view;
  // Browser "back" returns to the form instead of leaving the site
  if (view === "plan" && history.state?.view !== "plan") history.pushState({ view: "plan" }, "");
  if (view === "plan" && map) map.resize(); // the map was hidden, its size is stale
}

window.addEventListener("popstate", () => {
  if (!$("view-plan").hidden || !$("view-error").hidden || !$("view-loading").hidden) backToForm();
});

function backToForm() {
  // Clear before aborting: buildPlan sees state.abort !== its own and stays silent
  const running = state.abort;
  state.abort = null;
  running?.abort();
  renderSaved();
  show("form");
}

// ---------------------------------------------------------------------------
// Form screen
// ---------------------------------------------------------------------------

function renderInterests() {
  const box = $("interests");
  box.replaceChildren();
  for (const [key, label] of INTERESTS) {
    const chip = el("button", "chip" + (state.interests.has(key) ? " on" : ""), label);
    chip.type = "button";
    chip.addEventListener("click", () => {
      state.interests.has(key) ? state.interests.delete(key) : state.interests.add(key);
      renderInterests();
    });
    box.append(chip);
  }
}

function renderSaved() {
  const plans = store.list();
  $("saved-block").hidden = plans.length === 0;
  const list = $("saved-list");
  list.replaceChildren();
  for (const saved of plans) {
    const item = el("div", "saved-item");
    const text = el("div", "grow");
    text.append(el("div", "city", saved.plan.city));
    const date = new Date(saved.savedAt).toLocaleString("ru-RU", {
      day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit",
    });
    text.append(el("div", "sub", `Дней: ${saved.plan.days.length} · сохранён ${date}`));

    const del = el("button", "icon-btn", "🗑");
    del.setAttribute("aria-label", "Удалить");
    del.addEventListener("click", (e) => {
      e.stopPropagation(); // do not open the plan
      if (confirm(`Удалить маршрут «${saved.plan.city}»?`)) {
        store.remove(saved.id);
        renderSaved();
      }
    });

    item.append(text, del);
    item.addEventListener("click", () => openPlan(saved.plan, false));
    list.append(item);
  }
}

async function buildPlan() {
  const city = $("city").value.trim();
  if (!city) return;
  state.abort?.abort();
  const abort = new AbortController();
  state.abort = abort;
  const timer = setTimeout(() => abort.abort(), REQUEST_TIMEOUT_MS);
  show("loading");

  try {
    const resp = await fetch(API_PLAN, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        city, days: Number($("days").value), interests: [...state.interests], lang: "ru",
      }),
      signal: abort.signal,
    });
    const body = await resp.json().catch(() => null);
    if (!resp.ok) {
      // FastAPI errors: {"detail": "..."}; validation errors carry a list
      let detail = typeof body?.detail === "string" ? body.detail : JSON.stringify(body?.detail ?? "");
      // Non-JSON answer (proxy page, crash text): fall back to the HTTP status text
      if (!detail || detail === '""') detail = resp.statusText || "без описания";
      throw new Error(`Ошибка сервера ${resp.status}: ${detail}`);
    }
    store.save(body);
    openPlan(body, false);
  } catch (err) {
    if (abort.signal.aborted && state.abort !== abort) return; // user pressed Cancel / Back
    const msg = err.name === "AbortError"
      ? "Сервер не ответил за 6 минут. Попробуй ещё раз позже."
      : err instanceof TypeError
        ? "Нет связи с сервером. Проверь интернет."
        : err.message;
    $("error-text").textContent = msg;
    show("error");
  } finally {
    clearTimeout(timer);
    if (state.abort === abort) state.abort = null;
  }
}

async function showDemo() {
  try {
    const plan = await (await fetch(DEMO_URL)).json();
    openPlan(plan, true);
  } catch {
    $("error-text").textContent = "Не удалось загрузить демо.";
    show("error");
  }
}

// ---------------------------------------------------------------------------
// Plan screen: tabs, list, map
// ---------------------------------------------------------------------------

function openPlan(plan, isDemo) {
  state.plan = plan;
  state.isDemo = isDemo;
  state.dayIndex = 0;
  state.focused = null;
  $("plan-title").textContent = isDemo ? `${plan.city} · демо` : plan.city;
  show("plan");
  renderTabs();
  renderDay();
}

function currentDay() {
  return state.plan?.days[state.dayIndex];
}

function renderTabs() {
  const tabs = $("day-tabs");
  tabs.replaceChildren();
  tabs.hidden = state.plan.days.length < 2;
  state.plan.days.forEach((d, i) => {
    const tab = el("button", "tab" + (i === state.dayIndex ? " on" : ""), `День ${d.day}`);
    tab.addEventListener("click", () => {
      state.dayIndex = i;
      state.focused = null;
      renderTabs();
      renderDay();
    });
    tabs.append(tab);
  });
}

function renderDay() {
  renderList();
  updateMap(true);
  updateHereBanner();
}

function renderList() {
  const day = currentDay();
  const box = $("stop-list");
  box.replaceChildren();

  const head = el("div", "day-head");
  head.append(el("h2", null, day.title));
  head.append(el("p", null, `Пешком ≈ ${day.total_walk_km.toFixed(1)} км · остановок: ${day.stops.length}`));
  box.append(head);

  day.stops.forEach((stop, i) => {
    if (i > 0) {
      box.append(el("div", "walk", `🚶 ${stop.walk_from_prev_min} мин · ${stop.walk_from_prev_m} м`));
    }
    const [emoji, label] = CATEGORY[stop.place.category] || CATEGORY.sight;
    const card = el("div", "card" + (i === state.focused ? " on" : ""));
    card.id = `stop-${i}`;
    card.append(el("div", "badge" + (isFood(stop.place) ? " food" : ""), String(i + 1)));

    const body = el("div");
    body.append(el("div", "name", `${emoji} ${stop.place.name}`));
    body.append(el("div", "cat", label));
    if (stop.note) body.append(el("div", "note", stop.note));
    const go = el("a", "go", "Маршрут в Google Maps ↗");
    go.href = directionsUrl(stop.place);
    go.target = "_blank";
    go.rel = "noopener";
    go.addEventListener("click", (e) => e.stopPropagation()); // link only, no card focus
    body.append(go);
    card.append(body);

    card.addEventListener("click", () => focusStop(i, { flyMap: true, scrollList: false }));
    box.append(card);
  });
  box.scrollTop = 0;
}

/** Highlight a stop; optionally fly the map to it and/or scroll the list to it. */
function focusStop(i, { flyMap, scrollList }) {
  state.focused = i;
  document.querySelectorAll(".card.on").forEach((c) => c.classList.remove("on"));
  const card = $(`stop-${i}`);
  card?.classList.add("on");
  if (scrollList) card?.scrollIntoView({ behavior: "smooth", block: "center" });
  const stop = currentDay().stops[i];
  if (flyMap && map) map.flyTo({ center: [stop.place.lon, stop.place.lat], zoom: 16 });
  updateHereBanner();
}

// ---------------------------------------------------------------------------
// Map (MapLibre GL JS). Created once, data replaced per day.
// ---------------------------------------------------------------------------

let map = null;
let mapReady = false;

/** False when the map library did not load (offline, CDN down): the list still works. */
function mapAvailable() {
  return typeof maplibregl !== "undefined";
}

function ensureMap() {
  if (map) return;
  map = new maplibregl.Map({
    container: "map",
    style: MAP_STYLE,
    center: [12.4829, 41.8933],
    zoom: 13,
    attributionControl: { compact: true },
    dragRotate: false,
  });
  map.touchZoomRotate.disableRotation();
  map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");

  // Blue dot + "follow me" button; the browser asks for permission on first tap
  const geo = new maplibregl.GeolocateControl({
    positionOptions: { enableHighAccuracy: true },
    trackUserLocation: true,
    showAccuracyCircle: true,
  });
  map.addControl(geo, "top-right");
  geo.on("geolocate", (e) => {
    state.myPos = { lat: e.coords.latitude, lon: e.coords.longitude };
    updateHereBanner();
  });

  map.on("load", () => {
    map.addSource("route", { type: "geojson", data: emptyCollection() });
    map.addSource("stops", { type: "geojson", data: emptyCollection() });
    // Dashed = approximate: straight lines between stops, not streets
    map.addLayer({
      id: "route-line", type: "line", source: "route",
      layout: { "line-cap": "round", "line-join": "round" },
      paint: { "line-color": COLOR_SIGHT, "line-width": 4, "line-opacity": 0.8,
               "line-dasharray": [1, 1.5] },
    });
    map.addLayer({
      id: "stop-circles", type: "circle", source: "stops",
      paint: { "circle-radius": 13, "circle-color": ["get", "color"],
               "circle-stroke-color": "#ffffff", "circle-stroke-width": 2 },
    });
    map.addLayer({
      id: "stop-labels", type: "symbol", source: "stops",
      layout: { "text-field": ["get", "n"], "text-font": ["Noto Sans Bold"], "text-size": 12,
                "text-allow-overlap": true, "text-ignore-placement": true },
      paint: { "text-color": "#ffffff" },
    });

    map.on("click", "stop-circles", (e) => {
      const i = e.features?.[0]?.properties?.i;
      if (i !== undefined) focusStop(Number(i), { flyMap: false, scrollList: true });
    });
    map.on("mouseenter", "stop-circles", () => { map.getCanvas().style.cursor = "pointer"; });
    map.on("mouseleave", "stop-circles", () => { map.getCanvas().style.cursor = ""; });

    mapReady = true;
    updateMap(true);
  });
}

function emptyCollection() {
  return { type: "FeatureCollection", features: [] };
}

function updateMap(fit) {
  // No map library: hide the map area and let the list take the whole screen
  document.querySelector(".map-wrap").hidden = !mapAvailable();
  if (!mapAvailable()) return;
  ensureMap();
  const day = currentDay();
  if (!mapReady || !day) return; // "load" handler calls us again
  const coords = day.stops.map((s) => [s.place.lon, s.place.lat]); // GeoJSON order: [lon, lat]

  map.getSource("stops").setData({
    type: "FeatureCollection",
    features: day.stops.map((s, i) => ({
      type: "Feature",
      geometry: { type: "Point", coordinates: coords[i] },
      properties: { i, n: String(i + 1), color: isFood(s.place) ? COLOR_FOOD : COLOR_SIGHT },
    })),
  });
  map.getSource("route").setData(coords.length < 2 ? emptyCollection() : {
    type: "Feature", geometry: { type: "LineString", coordinates: coords }, properties: {},
  });

  if (fit && coords.length) {
    const bounds = coords.reduce((b, c) => b.extend(c), new maplibregl.LngLatBounds(coords[0], coords[0]));
    map.fitBounds(bounds, { padding: 50, maxZoom: 16, duration: 600 });
  }
}

// ---------------------------------------------------------------------------
// "Where am I": distance from my position to the selected (or first) stop
// ---------------------------------------------------------------------------

function updateHereBanner() {
  const banner = $("here-banner");
  const day = currentDay();
  if (!state.myPos || !day) { banner.hidden = true; return; }
  const stop = day.stops[state.focused ?? 0];
  const { meters, minutes } = walkEstimate(state.myPos.lat, state.myPos.lon, stop.place.lat, stop.place.lon);
  // Far away (e.g. cruise port outside the city): walking time is meaningless, suggest transit
  const far = meters > 5000;
  $("here-text").textContent = far
    ? `До «${stop.place.name}»: ${formatDistance(meters)} — лучше транспортом`
    : `До «${stop.place.name}»: ${formatDistance(meters)} · ~${minutes} мин пешком`;
  $("here-link").href = directionsUrl(stop.place, far ? "transit" : "walking");
  banner.hidden = false;
}

// ---------------------------------------------------------------------------
// Start
// ---------------------------------------------------------------------------

$("days").addEventListener("input", (e) => { $("days-value").textContent = e.target.value; });
$("city").addEventListener("input", (e) => { $("btn-build").disabled = !e.target.value.trim(); });
$("city").addEventListener("keydown", (e) => { if (e.key === "Enter") buildPlan(); });
$("btn-build").addEventListener("click", buildPlan);
$("btn-demo").addEventListener("click", showDemo);
$("btn-cancel").addEventListener("click", backToForm);
$("btn-retry").addEventListener("click", buildPlan);
$("btn-error-demo").addEventListener("click", showDemo);
$("btn-error-back").addEventListener("click", backToForm);
$("btn-back").addEventListener("click", () => {
  // Our own history entry exists: let "back" consume it, popstate does the rest
  if (history.state?.view === "plan") history.back(); else backToForm();
});

// After a page reload the browser may still hold our "plan" entry: drop it
if (history.state?.view === "plan") history.replaceState(null, "");
renderInterests();
renderSaved();
show("form");

// Service worker: lets the phone "install" the site and open saved plans offline
if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js").catch(() => { /* optional feature */ });
}
