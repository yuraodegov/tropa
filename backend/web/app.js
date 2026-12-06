// Tropa web client. Same screens as the Android app: form -> loading -> plan (map + list).
// Plain JavaScript, no build step: edit, refresh the browser, done.
"use strict";

// ---------------------------------------------------------------------------
// Config
// ---------------------------------------------------------------------------

// Same server that serves this page, so no address to configure
const API_PLAN = "/plan";
const API_INFO = "/place-info";
// OpenFreeMap: free vector tiles from OSM, no key (same style as Android)
const MAP_STYLE = "https://tiles.openfreemap.org/styles/liberty";
const STORE_KEY = "tropa.plans.v1";
const UI_KEY = "tropa.ui.v1";          // theme / accent / text size
const MAPS_KEY = "tropa.maps.v1";      // index of downloaded offline maps
const MAP_PROXY = "/map-proxy";
const LANG_KEY = "tropa.lang";
// First request for a new city can take minutes (server wake-up + Overpass)
const REQUEST_TIMEOUT_MS = 6 * 60 * 1000;

// Same walking model as backend/app/geo.py, so numbers match the server's
const WALK_DETOUR_FACTOR = 1.3;
const WALK_SPEED_M_PER_MIN = 80;

const COLOR_SIGHT = "#2E7D32";
const COLOR_FOOD = "#E65100";

// key = word the backend understands (INTEREST_CATEGORIES in rule.py)
const INTERESTS = ["history", "art", "food", "nature", "views"];
const CATEGORY_EMOJI = {
  sight: "🏛", museum: "🖼", viewpoint: "🔭", park: "🌳", restaurant: "🍝", cafe: "☕",
};

// ---------------------------------------------------------------------------
// Languages. Add a language = add a block here + backend notes.
// ---------------------------------------------------------------------------

const LANGS = {
  ru: { label: "Русский", locale: "ru-RU", dir: "ltr" },
  en: { label: "English", locale: "en-GB", dir: "ltr" },
  he: { label: "עברית", locale: "he-IL", dir: "rtl" },
};

const STRINGS = {
  ru: {
    appName: "Тропа", settings: "Настройки", language: "Язык",
    cityPh: "Например: Рим или Barcelona",
    interestsHint: "Ничего не выбрано — покажем самое известное в городе и еду по пути.",
    interestsPicked: "Только выбранное. Еда по пути — если отмечена «Еда». Если мест такого типа мало, добавим самое известное.",
    theme: "Тема", themeDark: "Тёмная", themeLight: "Светлая", themeAuto: "Как в системе",
    accent: "Цвет", textSize: "Размер текста", textNormal: "Обычный", textLarge: "Крупный",
    mapsTitle: "Скачанные карты: {n} из {max}", mapsEmpty: "Пока ничего не скачано.",
    mapsHint: "Карты скачиваются на экране маршрута. При скачивании новой сверх лимита удаляется самая старая.",
    dlMap: "📥 Скачать карту", dlInfo: "Карта района маршрута будет работать без интернета.",
    dlProgress: "Скачиваю карту… {p}%", dlDone: "✓ Карта есть офлайн · {mb} МБ",
    dlDelete: "Удалить", dlFail: "Карта не скачалась: {msg}", dlTooBig: "район слишком большой",
    dlNeedNet: "нужен интернет", tagMap: "📥 карта",
    city: "Город", days: "Дней: {n}", interests: "Интересы",
    i_history: "История", i_art: "Искусство", i_food: "Еда", i_nature: "Природа", i_views: "Виды",
    cityHours: "Время в городе: {n} ч", start: "Откуда едешь (необязательно)",
    startPh: "Например: Civitavecchia",
    hoursHint: "Сколько часов у тебя на город за день. Под это время подбираются места и еда: на 5 часов — обед и кофе, на 8+ — ещё завтрак и ужин.",
    startHint: "Порт, вокзал или отель за городом. Дорога туда и обратно посчитается и вычтется из времени в городе. Пусто — гуляешь прямо из центра.", returnBack: "Вернуться обратно к отправлению",
    t_title: "🚆 Дорога: {from} → {city}", t_drive: "{km} км · на машине ~{min} мин",
    t_plan: "В плане заложено ~{min} мин в одну сторону: запас на поезд, ожидание, пробки.",
    t_back: "Обратно столько же, плюс 30 мин запаса, чтобы не опоздать.",
    t_left: "На город остаётся ~{h} ч", t_transit: "Поезда и автобусы — Google Maps ↗",
    t_estimate: "Сервис маршрутов не ответил, время дороги примерное.",
    e_start_not_found: "Место «{start}» не найдено. Проверь написание.",
    e_start_too_far: "«{start}» дальше 250 км от города — это не поездка на день.",
    e_no_time_left: "Дорога туда и обратно займёт почти всё время. Добавь часов или убери место отправления.",
    build: "Построить маршрут",
    saved: "Мои маршруты", savedSub: "Дней: {d} · сохранён {date}",
    del: "Удалить", delConfirm: "Удалить маршрут «{city}»?",
    loadingTitle: "Строю маршрут…",
    loadingHint: "Это может занять 1–3 минуты: бесплатный сервер просыпается, если долго не работал, а места по новому городу собираются из OpenStreetMap. Готовый маршрут сохранится и дальше откроется сразу, без сервера.",
    cancel: "Отмена", errorTitle: "Не получилось", retry: "Повторить", back: "Назад",
    dayTab: "День {n}",
    daySummary: "Пешком ≈ {km} км · остановок: {n}", walkLeg: "🚶 {min} мин · {m} м",
    gmaps: "Маршрут в Google Maps ↗", howToGet: "Как добраться ↗",
    here: "До «{name}»: {dist} · ~{min} мин пешком",
    hereFar: "До «{name}»: {dist} — лучше транспортом",
    m: "м", km: "км",
    c_sight: "Достопримечательность", c_museum: "Музей", c_viewpoint: "Смотровая точка",
    c_park: "Парк", c_restaurant: "Ресторан", c_cafe: "Кафе",
    e_city_not_found: "Город «{city}» не найден. Проверь написание.",
    e_region_too_large: "«{name}» — это страна или регион, а не город. Маршрут строится пешком вокруг центра города: впиши город, например Рим или Тель-Авив.",
    e_too_few_places: "Вокруг центра этого места почти нет известных достопримечательностей в OpenStreetMap. Попробуй город побольше.",
    e_services_down: "Бесплатные картографические сервисы сейчас не отвечают. Попробуй через несколько минут.",
    e_network: "Нет связи с сервером. Проверь интернет.",
    e_timeout: "Сервер не ответил за 6 минут. Попробуй позже.",
    e_server: "Ошибка сервера {status}: {msg}",
    noDetails: "без описания",
    close: "Закрыть", readMore: "Читать в Википедии ↗", openGmaps: "Фото, отзывы, меню — Google Maps ↗",
    website: "Сайт ↗", hours: "Часы работы", cuisineLabel: "Кухня",
    loadingInfo: "Загружаю описание…", noInfo: "Описания в Википедии пока нет.",
    infoDown: "Не удалось загрузить описание.",
    w_sights: "Достопримечательности сейчас не загрузились, поэтому в маршруте только еда. Попробуй построить его ещё раз позже.",
    dataCredit: "Данные: OpenStreetMap, Wikidata, Википедия · Кафе: ",
    w_food: "Кафе и рестораны сейчас не загрузились, поэтому в маршруте только достопримечательности. Попробуй построить его ещё раз позже.", credit: "Фото и текст: Википедия, лицензия CC BY-SA",
  },
  en: {
    appName: "Tropa", settings: "Settings", language: "Language",
    cityPh: "E.g. Rome or Barcelona",
    interestsHint: "Nothing selected — the city's most famous places and food on the way.",
    interestsPicked: "Only what you picked. Meals on the way only with “Food”. If there are few such places, the most famous ones fill in.",
    theme: "Theme", themeDark: "Dark", themeLight: "Light", themeAuto: "System",
    accent: "Colour", textSize: "Text size", textNormal: "Normal", textLarge: "Large",
    mapsTitle: "Downloaded maps: {n} of {max}", mapsEmpty: "Nothing downloaded yet.",
    mapsHint: "Maps are downloaded on the route screen. Beyond the limit the oldest one is removed.",
    dlMap: "📥 Download map", dlInfo: "The route's area will work without internet.",
    dlProgress: "Downloading map… {p}%", dlDone: "✓ Map available offline · {mb} MB",
    dlDelete: "Delete", dlFail: "Map not downloaded: {msg}", dlTooBig: "area too large",
    dlNeedNet: "no internet", tagMap: "📥 map",
    city: "City", days: "Days: {n}", interests: "Interests",
    i_history: "History", i_art: "Art", i_food: "Food", i_nature: "Nature", i_views: "Views",
    cityHours: "Time in the city: {n} h", start: "Coming from (optional)",
    startPh: "E.g. Civitavecchia",
    hoursHint: "How many hours you have for the city per day. Places and meals are picked to fit: 5 hours gets lunch and coffee, 8+ adds breakfast and dinner.",
    startHint: "A port, a station or a hotel out of town. The trip there and back is estimated and taken out of the time in the city. Leave empty to start in the center.", returnBack: "Return to the start point",
    t_title: "🚆 Transfer: {from} → {city}", t_drive: "{km} km · ~{min} min by car",
    t_plan: "The plan reserves ~{min} min each way: margin for trains, waiting, traffic.",
    t_back: "Same way back, plus 30 min so you are not late.",
    t_left: "Time left for the city: ~{h} h", t_transit: "Trains and buses — Google Maps ↗",
    t_estimate: "The routing service didn't answer: the travel time is a rough estimate.",
    e_start_not_found: "“{start}” not found. Check the spelling.",
    e_start_too_far: "“{start}” is more than 250 km from the city — not a day trip.",
    e_no_time_left: "Getting there and back takes almost all the time. Add hours or remove the start point.",
    build: "Build route",
    saved: "My routes", savedSub: "{d} days · saved {date}",
    del: "Delete", delConfirm: "Delete the route “{city}”?",
    loadingTitle: "Building your route…",
    loadingHint: "This can take 1–3 minutes: the free server may be waking up, and places for a new city are collected from OpenStreetMap. The finished route is saved and opens instantly next time, even without the server.",
    cancel: "Cancel", errorTitle: "Something went wrong", retry: "Try again", back: "Back",
    dayTab: "Day {n}",
    daySummary: "Walk ≈ {km} km · {n} stops", walkLeg: "🚶 {min} min · {m} m",
    gmaps: "Directions in Google Maps ↗", howToGet: "How to get there ↗",
    here: "To “{name}”: {dist} · ~{min} min walk",
    hereFar: "To “{name}”: {dist} — better by transit",
    m: "m", km: "km",
    c_sight: "Sight", c_museum: "Museum", c_viewpoint: "Viewpoint",
    c_park: "Park", c_restaurant: "Restaurant", c_cafe: "Café",
    e_city_not_found: "City “{city}” not found. Check the spelling.",
    e_region_too_large: "“{name}” is a country or region, not a city. Routes are walking tours around a city center: enter a city, e.g. Rome or Tel Aviv.",
    e_too_few_places: "OpenStreetMap has very few known sights around this center. Try a bigger city.",
    e_services_down: "The free map services aren't responding right now. Try again in a few minutes.",
    e_network: "Can't reach the server. Check your internet connection.",
    e_timeout: "The server didn't answer within 6 minutes. Try again later.",
    e_server: "Server error {status}: {msg}",
    noDetails: "no details",
    close: "Close", readMore: "Read on Wikipedia ↗", openGmaps: "Photos, reviews, menu — Google Maps ↗",
    website: "Website ↗", hours: "Opening hours", cuisineLabel: "Cuisine",
    loadingInfo: "Loading description…", noInfo: "No Wikipedia description yet.",
    infoDown: "Couldn't load the description.",
    w_sights: "Sights didn't load right now, so this route has food only. Try building it again later.",
    dataCredit: "Data: OpenStreetMap, Wikidata, Wikipedia · Cafés: ",
    w_food: "Cafés and restaurants didn't load right now, so this route has sights only. Try building it again later.", credit: "Photo and text: Wikipedia, CC BY-SA",
  },
  he: {
    // Brand stays in Latin letters in Hebrew; see the note in the chat about "טרופה"
    appName: "Tropa", settings: "הגדרות", language: "שפה",
    cityPh: "למשל: רומא או Barcelona",
    interestsHint: "לא נבחר דבר — המקומות המפורסמים בעיר ואוכל בדרך.",
    interestsPicked: "רק מה שבחרת. אוכל בדרך — רק עם „אוכל”. אם יש מעט מקומות כאלה, נוסיף את המפורסמים.",
    theme: "ערכת נושא", themeDark: "כהה", themeLight: "בהירה", themeAuto: "לפי המערכת",
    accent: "צבע", textSize: "גודל טקסט", textNormal: "רגיל", textLarge: "גדול",
    mapsTitle: "מפות שהורדו: {n} מתוך {max}", mapsEmpty: "עדיין לא הורדו מפות.",
    mapsHint: "מורידים מפה במסך המסלול. מעבר למגבלה נמחקת הישנה ביותר.",
    dlMap: "📥 הורד מפה", dlInfo: "אזור המסלול יעבוד בלי אינטרנט.",
    dlProgress: "מוריד מפה… {p}%", dlDone: "✓ המפה זמינה אופליין · {mb} MB",
    dlDelete: "מחק", dlFail: "המפה לא הורדה: {msg}", dlTooBig: "האזור גדול מדי",
    dlNeedNet: "אין אינטרנט", tagMap: "📥 מפה",
    city: "עיר", days: "ימים: {n}", interests: "תחומי עניין",
    i_history: "היסטוריה", i_art: "אמנות", i_food: "אוכל", i_nature: "טבע", i_views: "נופים",
    cityHours: "זמן בעיר: {n} שע׳", start: "יוצאים מ־ (לא חובה)",
    startPh: "למשל: Civitavecchia",
    hoursHint: "כמה שעות יש לך לעיר ביום. המקומות והארוחות נבחרים לפי הזמן: ל-5 שעות ארוחת צהריים וקפה, ל-8 ומעלה גם בוקר וערב.",
    startHint: "נמל, תחנה או מלון מחוץ לעיר. הנסיעה הלוך וחזור תחושב ותורד מהזמן בעיר. ריק — מתחילים במרכז.", returnBack: "חזרה לנקודת היציאה",
    t_title: "🚆 נסיעה: {from} ← {city}", t_drive: "{km} ק״מ · כ-{min} דק׳ ברכב",
    t_plan: "בתוכנית שמורות כ-{min} דק׳ לכל כיוון: מרווח לרכבת, המתנה ופקקים.",
    t_back: "חזרה באותו זמן, ועוד 30 דק׳ כדי לא לאחר.",
    t_left: "נשאר לעיר: כ-{h} שע׳", t_transit: "רכבות ואוטובוסים — Google Maps ↗",
    t_estimate: "שירות המסלולים לא ענה: זמן הנסיעה משוער.",
    e_start_not_found: "„{start}” לא נמצא. בדוק את האיות.",
    e_start_too_far: "„{start}” רחוק יותר מ-250 ק״מ מהעיר — זה לא טיול של יום.",
    e_no_time_left: "הנסיעה הלוך וחזור לוקחת כמעט את כל הזמן. הוסף שעות או הסר את נקודת היציאה.",
    build: "בנה מסלול",
    saved: "המסלולים שלי", savedSub: "ימים: {d} · נשמר {date}",
    del: "מחק", delConfirm: "למחוק את המסלול „{city}”?",
    loadingTitle: "בונה מסלול…",
    loadingHint: "זה עשוי לקחת 1–3 דקות: השרת החינמי מתעורר אם לא עבד זמן מה, והמקומות בעיר חדשה נאספים מ-OpenStreetMap. המסלול המוכן יישמר ובפעם הבאה ייפתח מיד, גם בלי שרת.",
    cancel: "ביטול", errorTitle: "משהו השתבש", retry: "נסה שוב", back: "חזרה",
    dayTab: "יום {n}",
    daySummary: "הליכה ≈ {km} ק״מ · {n} עצירות", walkLeg: "🚶 {min} דק׳ · {m} מ׳",
    gmaps: "ניווט ב-Google Maps ↗", howToGet: "איך מגיעים ↗",
    here: "עד „{name}”: {dist} · כ-{min} דק׳ הליכה",
    hereFar: "עד „{name}”: {dist} — עדיף בתחבורה ציבורית",
    m: "מ׳", km: "ק״מ",
    c_sight: "אתר", c_museum: "מוזיאון", c_viewpoint: "נקודת תצפית",
    c_park: "פארק", c_restaurant: "מסעדה", c_cafe: "בית קפה",
    e_city_not_found: "העיר „{city}” לא נמצאה. בדוק את האיות.",
    e_region_too_large: "„{name}” היא מדינה או אזור, לא עיר. המסלול הוא סיור רגלי סביב מרכז העיר: הזן עיר, למשל רומא או תל אביב.",
    e_too_few_places: "ב-OpenStreetMap כמעט אין אתרים מוכרים סביב המרכז הזה. נסה עיר גדולה יותר.",
    e_services_down: "שירותי המפות החינמיים לא מגיבים כרגע. נסה שוב בעוד כמה דקות.",
    e_network: "אין חיבור לשרת. בדוק את החיבור לאינטרנט.",
    e_timeout: "השרת לא ענה תוך 6 דקות. נסה שוב מאוחר יותר.",
    e_server: "שגיאת שרת {status}: {msg}",
    noDetails: "ללא פירוט",
    close: "סגור", readMore: "לקריאה בוויקיפדיה ↗", openGmaps: "תמונות, ביקורות, תפריט — Google Maps ↗",
    website: "אתר ↗", hours: "שעות פתיחה", cuisineLabel: "מטבח",
    loadingInfo: "טוען תיאור…", noInfo: "אין עדיין תיאור בוויקיפדיה.",
    infoDown: "לא ניתן לטעון את התיאור.",
    w_sights: "האתרים לא נטענו כרגע, ולכן המסלול כולל רק אוכל. נסה לבנות אותו שוב מאוחר יותר.",
    dataCredit: "נתונים: OpenStreetMap, Wikidata, ויקיפדיה · בתי קפה: ",
    w_food: "בתי הקפה והמסעדות לא נטענו כרגע, ולכן המסלול כולל רק אתרים. נסה לבנות אותו שוב מאוחר יותר.", credit: "תמונה וטקסט: ויקיפדיה, רישיון CC BY-SA",
  },
};

// Backend error codes -> our text keys (several codes share one message)
const ERROR_KEYS = {
  city_not_found: "e_city_not_found", region_too_large: "e_region_too_large",
  too_few_places: "e_too_few_places", geocoder_down: "e_services_down",
  places_down: "e_services_down", start_not_found: "e_start_not_found",
  start_too_far: "e_start_too_far", no_time_left: "e_no_time_left",
};

// Server warning codes (plan still built, something is missing) -> text keys
const WARNING_KEYS = { food_unavailable: "w_food", sights_unavailable: "w_sights" };

function detectLang() {
  try {
    const saved = localStorage.getItem(LANG_KEY);
    if (saved && LANGS[saved]) return saved;
  } catch { /* storage blocked */ }
  const nav = (navigator.language || "en").slice(0, 2);
  return LANGS[nav] ? nav : "en";
}

let lang = detectLang();

/** Translate: t("days", {n: 3}) -> "Дней: 3". Missing keys fall back to English. */
function t(key, vars = {}) {
  const text = STRINGS[lang][key] ?? STRINGS.en[key] ?? key;
  return text.replace(/\{(\w+)\}/g, (_, k) => (vars[k] ?? `{${k}}`));
}

function applyLanguage() {
  const root = document.documentElement;
  root.lang = lang;
  root.dir = LANGS[lang].dir; // Hebrew: the whole layout mirrors right-to-left
  document.title = t("appName");
  document.querySelectorAll("[data-i18n]").forEach((n) => { n.textContent = t(n.dataset.i18n); });
  document.querySelectorAll("[data-i18n-label]").forEach((n) => {
    n.setAttribute("aria-label", t(n.dataset.i18nLabel));
  });
  $("days-label").textContent = t("days", { n: $("days").value });
  $("hours-label").textContent = t("cityHours", { n: $("hours").value });
  document.querySelectorAll("[data-i18n-ph]").forEach((n) => { n.placeholder = t(n.dataset.i18nPh); });
  renderInterests();
  renderSaved();
  renderLangOptions();
  renderUiOptions();
  renderMapsList();
}

function setLanguage(code) {
  lang = code;
  try { localStorage.setItem(LANG_KEY, code); } catch { /* storage blocked */ }
  applyLanguage();
}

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
  return m < 1000 ? `${m} ${t("m")}` : `${(m / 1000).toFixed(1)} ${t("km")}`;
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
    this.write([{ id, savedAt: Date.now(), plan }, ...this.list()]);
    return id;
  },
  remove(id) {
    this.write(this.list().filter((p) => p.id !== id));
    offlineMaps.remove(id); // its offline map is useless without the plan
  },
};

// ---------------------------------------------------------------------------
// State + view switching
// ---------------------------------------------------------------------------

const state = {
  interests: new Set(),   // nothing preselected: the traveller decides
  plan: null,
  planId: null,           // id of the saved plan on screen (offline map belongs to it)
  dayIndex: 0,
  focused: null,      // index of the highlighted stop in the current day
  myPos: null,        // {lat, lon} from geolocation, null until the user allows it
  abort: null,        // AbortController of the running request
};

const VIEWS = ["form", "settings", "loading", "error", "plan"];

function show(view) {
  for (const v of VIEWS) $(`view-${v}`).hidden = v !== view;
  // Browser "back" returns to the form instead of leaving the site
  if ((view === "plan" || view === "settings") && history.state?.view !== view) {
    history.pushState({ view }, "");
  }
  if (view === "plan" && map) map.resize(); // the map was hidden, its size is stale
}

window.addEventListener("popstate", () => {
  if ($("view-form").hidden) backToForm();
});

function backToForm() {
  closeSheet();
  // Clear before aborting: buildPlan sees state.abort !== its own and stays silent
  const running = state.abort;
  state.abort = null;
  running?.abort();
  renderSaved();
  show("form");
}

/** Leave a screen that has its own history entry: "back" consumes it, popstate does the rest. */
function goBack() {
  if (history.state?.view) history.back(); else backToForm();
}

function showError(message, detail = "") {
  $("error-text").textContent = message;
  $("error-detail").textContent = detail;
  $("error-detail").hidden = !detail;
  show("error");
}

// ---------------------------------------------------------------------------
// Form + settings
// ---------------------------------------------------------------------------

function renderInterests() {
  const box = $("interests");
  box.replaceChildren();
  for (const key of INTERESTS) {
    const chip = el("button", "chip" + (state.interests.has(key) ? " on" : ""), t(`i_${key}`));
    chip.type = "button";
    chip.addEventListener("click", () => {
      state.interests.has(key) ? state.interests.delete(key) : state.interests.add(key);
      renderInterests();
    });
    box.append(chip);
  }
  // The hint explains the empty choice; with a choice it would only confuse
  const hint = $("interests-hint");
  hint.textContent = t(state.interests.size ? "interestsPicked" : "interestsHint");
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
    const date = new Date(saved.savedAt).toLocaleString(LANGS[lang].locale, {
      day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit",
    });
    const sub = el("div", "sub", t("savedSub", { d: saved.plan.days.length, date }));
    if (offlineMaps.get(saved.id)) sub.append(el("span", "tag", t("tagMap")));
    text.append(sub);

    const del = el("button", "icon-btn", "🗑");
    del.setAttribute("aria-label", t("del"));
    del.addEventListener("click", (e) => {
      e.stopPropagation(); // do not open the plan
      if (confirm(t("delConfirm", { city: saved.plan.city }))) {
        store.remove(saved.id);
        renderSaved();
      }
    });

    item.append(text, del);
    item.addEventListener("click", () => openPlan(saved.plan, saved.id));
    list.append(item);
  }
}

function renderLangOptions() {
  const box = $("lang-options");
  box.replaceChildren();
  for (const [code, info] of Object.entries(LANGS)) {
    const opt = el("button", "option" + (code === lang ? " on" : ""), info.label);
    opt.type = "button";
    opt.lang = code; // correct font shaping/direction for the label itself
    opt.addEventListener("click", () => setLanguage(code));
    box.append(opt);
  }
}

// ---------------------------------------------------------------------------
// Look: theme, accent colour, text size (settings screen)
// ---------------------------------------------------------------------------

const UI_DEFAULT = { theme: "dark", accent: "green", text: "normal" };
const ACCENTS = { green: "#2e7d32", blue: "#1565c0", orange: "#e65100", purple: "#6a1b9a", teal: "#00695c" };

function uiPrefs() {
  try {
    return { ...UI_DEFAULT, ...JSON.parse(localStorage.getItem(UI_KEY) || "{}") };
  } catch {
    return { ...UI_DEFAULT };
  }
}

/** Same as the small script in <head>, plus the browser bar colour. */
function applyUi() {
  const ui = uiPrefs();
  const root = document.documentElement;
  root.dataset.theme = ui.theme;
  root.dataset.accent = ui.accent;
  root.dataset.text = ui.text;
  const bg = getComputedStyle(root).getPropertyValue("--bg").trim();
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", bg);
}

function setUi(key, value) {
  try { localStorage.setItem(UI_KEY, JSON.stringify({ ...uiPrefs(), [key]: value })); } catch { /* blocked */ }
  applyUi();
  renderUiOptions();
}

function renderSegment(boxId, key, options) {
  const box = $(boxId);
  box.replaceChildren();
  const current = uiPrefs()[key];
  for (const [value, label] of options) {
    const b = el("button", value === current ? "on" : "", t(label));
    b.type = "button";
    b.addEventListener("click", () => setUi(key, value));
    box.append(b);
  }
}

function renderUiOptions() {
  renderSegment("theme-options", "theme",
    [["dark", "themeDark"], ["light", "themeLight"], ["auto", "themeAuto"]]);
  renderSegment("text-options", "text", [["normal", "textNormal"], ["large", "textLarge"]]);
  const box = $("accent-options");
  box.replaceChildren();
  for (const [name, color] of Object.entries(ACCENTS)) {
    const sw = el("button", "swatch" + (uiPrefs().accent === name ? " on" : ""));
    sw.type = "button";
    sw.style.background = color;
    sw.setAttribute("aria-label", name);
    sw.addEventListener("click", () => setUi("accent", name));
    box.append(sw);
  }
}

// ---------------------------------------------------------------------------
// Offline maps: the tiles of a plan's area saved on the phone (Cache Storage).
// OpenFreeMap allows it within limits: <= 3000 files and <= 50 MB per download,
// <= 4 parallel requests, an app User-Agent (added by the server's /map-proxy).
// The service worker answers the map's requests from these caches when offline.
// ---------------------------------------------------------------------------

const OFFLINE = {
  MAX_MAPS: 10,                 // the 11th download removes the oldest map
  MAX_FILES: 3000,
  MAX_BYTES: 50 * 1024 * 1024,
  PARALLEL: 4,
  MIN_ZOOM: 10,
  MAX_ZOOM: 14,                 // vector tiles stop at 14; closer zooms reuse them
  MARGIN_DEG: 0.01,             // ~1 km around the stops
  // Latin, Latin extended, Cyrillic, Hebrew, punctuation: labels in our 3 languages
  FONT_RANGES: ["0-255", "256-511", "1024-1279", "1280-1535", "8192-8447"],
};

const offlineMaps = {
  downloading: null,            // { id, p } while a download runs
  error: null,                  // { id, msg } of the last failed download
  supported() { return "caches" in window; },
  list() {
    try { return JSON.parse(localStorage.getItem(MAPS_KEY) || "[]"); } catch { return []; }
  },
  write(list) {
    try { localStorage.setItem(MAPS_KEY, JSON.stringify(list)); } catch { /* full/blocked */ }
  },
  get(id) { return this.list().find((m) => m.id === id); },
  cacheName(id) { return `tropa-map-${id}`; },
  async remove(id) {
    this.write(this.list().filter((m) => m.id !== id));
    if (this.supported()) await caches.delete(this.cacheName(id)).catch(() => {});
  },
};

function lonToTileX(lon, z) {
  return Math.floor(((lon + 180) / 360) * 2 ** z);
}

function latToTileY(lat, z) {
  const r = (lat * Math.PI) / 180;
  return Math.floor(((1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2) * 2 ** z);
}

/** Area of all stops of all days, plus a margin to walk around. */
function planBBox(plan) {
  const pts = plan.days.flatMap((d) => d.stops.map((s) => s.place));
  const lats = pts.map((p) => p.lat);
  const lons = pts.map((p) => p.lon);
  const m = OFFLINE.MARGIN_DEG;
  return { s: Math.min(...lats) - m, n: Math.max(...lats) + m,
           w: Math.min(...lons) - m, e: Math.max(...lons) + m };
}

async function viaProxy(url) {
  const resp = await fetch(`${MAP_PROXY}?u=${encodeURIComponent(url)}`);
  if (!resp.ok) throw Object.assign(new Error(`HTTP ${resp.status}`), { status: resp.status });
  return resp;
}

/** Every file the map needs for this area: style, sprites, fonts, tiles. */
async function mapFiles(bbox) {
  const urls = [MAP_STYLE];
  const style = await (await viaProxy(MAP_STYLE)).json();

  const sprites = typeof style.sprite === "string" ? [style.sprite] : (style.sprite ?? []).map((s) => s.url);
  for (const base of sprites) {
    for (const ext of [".json", ".png", "@2x.json", "@2x.png"]) urls.push(base + ext);
  }

  if (style.glyphs) {
    const stacks = new Set(["Noto Sans Bold"]); // our own stop numbers
    for (const layer of style.layers ?? []) {
      const font = layer.layout?.["text-font"];
      if (Array.isArray(font) && font.every((f) => typeof f === "string")) stacks.add(font.join(","));
    }
    for (const stack of stacks) {
      for (const range of OFFLINE.FONT_RANGES) {
        urls.push(style.glyphs.replace("{fontstack}", stack).replace("{range}", range));
      }
    }
  }

  for (const src of Object.values(style.sources ?? {})) {
    let { tiles, minzoom = 0, maxzoom = 14 } = src;
    if (src.url) { // TileJSON: the real tile address (it changes with every weekly map update)
      urls.push(src.url);
      const tj = await (await viaProxy(src.url)).json();
      tiles = tj.tiles;
      minzoom = tj.minzoom ?? minzoom;
      maxzoom = tj.maxzoom ?? maxzoom;
    }
    if (!tiles?.length) continue;
    const from = Math.max(minzoom, Math.min(OFFLINE.MIN_ZOOM, maxzoom));
    for (let z = from; z <= Math.min(maxzoom, OFFLINE.MAX_ZOOM); z++) {
      for (let x = lonToTileX(bbox.w, z); x <= lonToTileX(bbox.e, z); x++) {
        for (let y = latToTileY(bbox.n, z); y <= latToTileY(bbox.s, z); y++) {
          urls.push(tiles[0].replace("{z}", z).replace("{x}", x).replace("{y}", y));
        }
      }
    }
  }
  return urls;
}

/** Fonts may be requested with the font name encoded or not: keep both spellings. */
function cacheKeys(url) {
  const i = url.indexOf("/fonts/");
  if (i < 0) return [url];
  const [stack, file] = url.slice(i + 7).split("/");
  return [url, `${url.slice(0, i + 7)}${encodeURIComponent(stack)}/${file}`];
}

async function downloadMap(id, plan, onProgress) {
  if (!navigator.onLine) throw new Error(t("dlNeedNet"));
  const urls = await mapFiles(planBBox(plan));
  if (urls.length > OFFLINE.MAX_FILES) throw new Error(t("dlTooBig"));

  // Make room: the list is newest first, so the oldest map is at the end
  const others = offlineMaps.list().filter((m) => m.id !== id);
  while (others.length >= OFFLINE.MAX_MAPS) await offlineMaps.remove(others.pop().id);

  const cache = await caches.open(offlineMaps.cacheName(id));
  let next = 0;
  let done = 0;
  let bytes = 0;
  const worker = async () => {
    while (next < urls.length) {
      const url = urls[next++];
      try {
        const resp = await viaProxy(url);
        const blob = await resp.blob();
        bytes += blob.size;
        if (bytes > OFFLINE.MAX_BYTES) throw new Error(t("dlTooBig"));
        const type = resp.headers.get("content-type") || "application/octet-stream";
        for (const key of cacheKeys(url)) {
          await cache.put(key, new Response(blob, { headers: { "Content-Type": type } }));
        }
      } catch (err) {
        if (err.status !== 404) throw err; // 404 = no data there (sea, empty font range)
      }
      onProgress(Math.round((++done / urls.length) * 100));
    }
  };
  try {
    await Promise.all(Array.from({ length: OFFLINE.PARALLEL }, worker));
  } catch (err) {
    await caches.delete(offlineMaps.cacheName(id)).catch(() => {});
    throw err;
  }
  offlineMaps.write([{ id, city: plan.city, at: Date.now(), files: urls.length, bytes },
                     ...offlineMaps.list().filter((m) => m.id !== id)]);
  // Ask the browser not to clear our storage when space runs low
  navigator.storage?.persist?.().catch(() => {});
}

function megabytes(bytes) {
  return (bytes / 1024 / 1024).toFixed(1);
}

/** Row on the plan screen: download button / progress / "available offline". */
function offlineRow() {
  const row = el("div", "offline");
  row.id = "offline-row";
  const id = state.planId;
  if (!offlineMaps.supported() || !id) { row.hidden = true; return row; }

  const text = el("div", "grow");
  const running = offlineMaps.downloading?.id === id ? offlineMaps.downloading : null;
  const saved = offlineMaps.get(id);
  if (running) {
    text.append(el("div", null, t("dlProgress", { p: running.p })));
    const bar = el("div", "progress");
    const fill = el("div");
    fill.style.width = `${running.p}%`;
    bar.append(fill);
    text.append(bar);
    row.append(text);
  } else if (saved) {
    text.textContent = t("dlDone", { mb: megabytes(saved.bytes) });
    const del = el("button", "btn outline", t("dlDelete"));
    del.addEventListener("click", async () => { await offlineMaps.remove(id); refreshOfflineRow(); });
    row.append(text, del);
  } else {
    const err = offlineMaps.error?.id === id ? offlineMaps.error.msg : "";
    text.textContent = err ? t("dlFail", { msg: err }) : t("dlInfo");
    const btn = el("button", "btn primary", t("dlMap"));
    btn.disabled = Boolean(offlineMaps.downloading); // one download at a time
    btn.addEventListener("click", () => startDownload(id, state.plan));
    row.append(text, btn);
  }
  return row;
}

function refreshOfflineRow() {
  $("offline-row")?.replaceWith(offlineRow());
  renderMapsList();
}

async function startDownload(id, plan) {
  offlineMaps.error = null;
  offlineMaps.downloading = { id, p: 0 };
  refreshOfflineRow();
  try {
    await downloadMap(id, plan, (p) => {
      offlineMaps.downloading.p = p;
      if (state.planId === id) refreshOfflineRow();
    });
  } catch (err) {
    offlineMaps.error = { id, msg: err.message || String(err) };
  } finally {
    offlineMaps.downloading = null;
    refreshOfflineRow();
  }
}

/** Settings: downloaded maps with sizes and a delete button each. */
function renderMapsList() {
  const maps = offlineMaps.list();
  $("maps-title").textContent = t("mapsTitle", { n: maps.length, max: OFFLINE.MAX_MAPS });
  const box = $("maps-list");
  box.replaceChildren();
  if (!maps.length) box.append(el("div", "muted", t("mapsEmpty")));
  for (const m of maps) {
    const item = el("div", "saved-item");
    const text = el("div", "grow");
    text.append(el("div", "city", m.city));
    const date = new Date(m.at).toLocaleDateString(LANGS[lang].locale);
    text.append(el("div", "sub", `${date} · ${megabytes(m.bytes)} MB`));
    const del = el("button", "icon-btn", "🗑");
    del.setAttribute("aria-label", t("del"));
    del.addEventListener("click", async () => { await offlineMaps.remove(m.id); renderMapsList(); renderSaved(); });
    item.append(text, del);
    box.append(item);
  }
}

/** Text for a failed /plan call: our translation for known codes, server text otherwise. */
function errorText(status, body) {
  const detail = body?.detail;
  if (detail && typeof detail === "object" && ERROR_KEYS[detail.code]) {
    return t(ERROR_KEYS[detail.code], {
      city: $("city").value.trim(), start: $("start").value.trim(), name: detail.name ?? "",
    });
  }
  let msg = typeof detail === "string" ? detail : detail?.message;
  // Non-JSON answer (proxy page, crash text): fall back to the HTTP status text
  if (!msg) msg = body?.statusText || t("noDetails");
  return t("e_server", { status, msg });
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
        city, days: Number($("days").value), interests: [...state.interests], lang,
        hours: Number($("hours").value),
        start: $("start").value.trim() || null,
        return_to_start: $("return").checked,
      }),
      signal: abort.signal,
    });
    const body = await resp.json().catch(() => ({ statusText: resp.statusText }));
    if (!resp.ok) throw Object.assign(new Error("http"), { status: resp.status, body });
    openPlan(body, store.save(body));
  } catch (err) {
    if (state.abort !== abort) return; // user pressed Cancel / Back
    if (err.status) {
      // For service failures also show the server's own reason, e.g. "overpass-api.de -> ReadTimeout"
      const d = err.body?.detail;
      const tech = d && typeof d === "object" && /_down$/.test(d.code ?? "") ? d.message : "";
      showError(errorText(err.status, err.body), tech);
    }
    else if (err.name === "AbortError") showError(t("e_timeout"));
    else showError(t("e_network"));
  } finally {
    clearTimeout(timer);
    if (state.abort === abort) state.abort = null;
  }
}

// ---------------------------------------------------------------------------
// Plan screen: tabs, list, map
// ---------------------------------------------------------------------------

function openPlan(plan, id) {
  state.plan = plan;
  state.planId = id;
  state.dayIndex = 0;
  state.focused = null;
  $("plan-title").textContent = plan.city;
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
    const tab = el("button", "tab" + (i === state.dayIndex ? " on" : ""), t("dayTab", { n: d.day }));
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

  // Soft problems from the server (e.g. food service down): say it, don't hide it
  for (const w of state.plan.warnings ?? []) {
    if (WARNING_KEYS[w]) box.append(el("div", "notice", t(WARNING_KEYS[w])));
  }

  box.append(offlineRow());
  if (state.plan.transfer) box.append(transferCard(state.plan));

  const head = el("div", "day-head");
  head.append(el("h2", null, day.title));
  head.append(el("p", null, t("daySummary", { km: day.total_walk_km.toFixed(1), n: day.stops.length })));
  box.append(head);

  day.stops.forEach((stop, i) => {
    if (i > 0) {
      box.append(el("div", "walk", t("walkLeg", { min: stop.walk_from_prev_min, m: stop.walk_from_prev_m })));
    }
    const category = CATEGORY_EMOJI[stop.place.category] ? stop.place.category : "sight";
    const card = el("div", "card" + (i === state.focused ? " on" : ""));
    card.id = `stop-${i}`;
    card.append(el("div", "badge" + (isFood(stop.place) ? " food" : ""), String(i + 1)));

    const body = el("div");
    body.append(el("div", "name", `${CATEGORY_EMOJI[category]} ${stop.place.name}`));
    body.append(el("div", "cat", t(`c_${category}`)));
    if (stop.note) body.append(el("div", "note", stop.note));
    const go = el("a", "go", t("gmaps"));
    go.href = directionsUrl(stop.place);
    go.target = "_blank";
    go.rel = "noopener";
    go.addEventListener("click", (e) => e.stopPropagation()); // link only, no card focus
    body.append(go);
    card.append(body);

    card.addEventListener("click", () => {
      focusStop(i, { flyMap: true, scrollList: false });
      openSheet(stop);
    });
    box.append(card);
  });

  // Data credits; the Geoapify free plan requires a visible "Powered by Geoapify" link
  const credit = el("p", "credit", t("dataCredit"));
  const geo = el("a", null, "Powered by Geoapify");
  geo.href = "https://www.geoapify.com/";
  geo.target = "_blank";
  geo.rel = "noopener";
  credit.append(geo);
  box.append(credit);
  box.scrollTop = 0;
}

/** "Port -> city and back" block: drive time, what the plan reserves, transit link. */
function transferCard(plan) {
  const tr = plan.transfer;
  const card = el("div", "transfer");
  card.append(el("div", "name", t("t_title", { from: tr.from_name, city: plan.city })));
  card.append(el("div", "cat", t("t_drive", { km: Math.round(tr.distance_km), min: tr.drive_min })));
  card.append(el("div", "note", t("t_plan", { min: tr.one_way_min })));
  if (tr.round_trip) card.append(el("div", "note", t("t_back")));
  card.append(el("div", "left", t("t_left", { h: tr.walk_hours })));
  if (tr.source !== "osrm") card.append(el("div", "cat", t("t_estimate")));
  // No free worldwide timetable API: Google Maps shows the real trains and buses
  const url = "https://www.google.com/maps/dir/?api=1&travelmode=transit"
    + `&origin=${tr.from_lat},${tr.from_lon}&destination=${plan.center_lat},${plan.center_lon}`;
  card.append(linkButton(t("t_transit"), url));
  return card;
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

/** Map files are read through "tropa://": the saved offline copy when there is one.
 *  Done in the page (not only in the service worker) because Safari does not always
 *  send requests of the map's background worker through the service worker. */
let offlineProtocolReady = false;
function registerOfflineProtocol() {
  if (offlineProtocolReady || !offlineMaps.supported()) return;
  offlineProtocolReady = true;
  maplibregl.addProtocol("tropa", async (params, abort) => {
    const url = params.url.replace(/^tropa:\/\//, "https://");
    const path = new URL(url).pathname;
    // Tiles, fonts, sprites never change at one address: saved copy first.
    // Style and TileJSON change with weekly map updates: network first.
    const fixed = /\/\d+\/\d+\/\d+\.\w+$/.test(path) || path.startsWith("/fonts/") || path.startsWith("/sprites/");
    let resp = fixed ? await caches.match(url) : null;
    if (!resp) {
      try {
        resp = await fetch(url, { signal: abort.signal });
      } catch (err) {
        resp = await caches.match(url);
        if (!resp) throw err;
      }
    }
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    if (params.type === "json") return { data: await resp.json() };
    if (params.type === "string") return { data: await resp.text() };
    return { data: await resp.arrayBuffer() };
  });
}

function ensureMap() {
  if (map) return;
  registerOfflineProtocol();
  map = new maplibregl.Map({
    container: "map",
    style: MAP_STYLE,
    // Every OpenFreeMap request goes through the "tropa://" handler above
    transformRequest: (url) => (offlineProtocolReady && url.startsWith("https://tiles.openfreemap.org/")
      ? { url: url.replace(/^https:\/\//, "tropa://") } : undefined),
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
      if (i === undefined) return;
      focusStop(Number(i), { flyMap: false, scrollList: true });
      openSheet(currentDay().stops[Number(i)]);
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
  const vars = { name: stop.place.name, dist: formatDistance(meters), min: minutes };
  $("here-text").textContent = far ? t("hereFar", vars) : t("here", vars);
  $("here-link").href = directionsUrl(stop.place, far ? "transit" : "walking");
  banner.hidden = false;
}

// ---------------------------------------------------------------------------
// Place card: photo + description (Wikipedia) or food details (OSM tags)
// ---------------------------------------------------------------------------

const infoCache = new Map(); // "Q123|ru" -> info, or null for "no article"
let sheetToken = 0;          // ignores answers that arrive after the card changed

/** Only http(s) links from map data: a "javascript:" URL in OSM must never become a link. */
function safeUrl(url) {
  if (!url) return null;
  const full = /^https?:\/\//i.test(url) ? url : `https://${url}`;
  try {
    const u = new URL(full);
    return u.protocol === "https:" || u.protocol === "http:" ? u.href : null;
  } catch {
    return null;
  }
}

function linkButton(text, href) {
  const a = el("a", "btn outline small", text);
  a.href = href;
  a.target = "_blank";
  a.rel = "noopener";
  return a;
}

function gmapsSearchUrl(place) {
  const p = new URLSearchParams({ api: "1", query: `${place.name}, ${state.plan?.city ?? ""}` });
  return `https://www.google.com/maps/search/?${p}`;
}

function openSheet(stop) {
  const place = stop.place;
  const token = ++sheetToken;
  const category = CATEGORY_EMOJI[place.category] ? place.category : "sight";

  $("sheet-name").textContent = `${CATEGORY_EMOJI[category]} ${place.name}`;
  $("sheet-cat").textContent = t(`c_${category}`);
  $("sheet-note").textContent = stop.note || "";
  $("sheet-note").hidden = !stop.note;
  $("sheet-img").hidden = true;
  $("sheet-img").removeAttribute("src");
  $("sheet-credit").hidden = true;

  // Facts from OpenStreetMap: what a hungry walker needs at a glance
  const facts = $("sheet-facts");
  facts.replaceChildren();
  const addFact = (label, value) => {
    facts.append(el("dt", null, label), el("dd", null, value));
  };
  // Cuisine is already in the note, translated; only hours are new information here
  if (place.tags?.opening_hours) addFact(t("hours"), place.tags.opening_hours);

  const links = $("sheet-links");
  links.replaceChildren(linkButton(t("gmaps"), directionsUrl(place)));
  const site = safeUrl(place.tags?.website);
  if (site) links.append(linkButton(t("website"), site));
  if (isFood(place)) links.append(linkButton(t("openGmaps"), gmapsSearchUrl(place)));

  const extract = $("sheet-extract");
  const qid = place.tags?.wikidata;
  if (qid) {
    extract.textContent = t("loadingInfo");
    extract.className = "extract muted";
    loadInfo(qid).then((info) => {
      if (token !== sheetToken) return; // the user already opened another place
      fillInfo(info);
    });
  } else {
    // Restaurants and cafes rarely have Wikipedia pages: Google Maps link covers them
    extract.textContent = isFood(place) ? "" : t("noInfo");
    extract.className = "extract muted";
  }

  $("sheet").hidden = false;
  document.querySelector(".sheet-panel").scrollTop = 0;
}

async function loadInfo(qid) {
  const key = `${qid}|${lang}`;
  if (infoCache.has(key)) return infoCache.get(key);
  try {
    const resp = await fetch(`${API_INFO}?${new URLSearchParams({ wikidata: qid, lang })}`);
    if (resp.status === 404) { infoCache.set(key, null); return null; }
    if (!resp.ok) return { error: true };           // not cached: may work next time
    const info = await resp.json();
    infoCache.set(key, info);
    return info;
  } catch {
    return { error: true };
  }
}

function fillInfo(info) {
  const extract = $("sheet-extract");
  if (!info || info.error) {
    extract.textContent = info?.error ? t("infoDown") : t("noInfo");
    extract.className = "extract muted";
    return;
  }
  extract.textContent = info.extract || "";
  extract.className = "extract";
  const img = $("sheet-img");
  const src = safeUrl(info.image);
  if (src) {
    img.src = src;
    img.alt = info.title || "";
    img.hidden = false;
    img.onerror = () => { img.hidden = true; };
  }
  const wiki = safeUrl(info.url);
  if (wiki) $("sheet-links").append(linkButton(t("readMore"), wiki));
  $("sheet-credit").hidden = false;
}

function closeSheet() {
  sheetToken++;
  $("sheet").hidden = true;
}

// ---------------------------------------------------------------------------
// Start
// ---------------------------------------------------------------------------

$("days").addEventListener("input", (e) => { $("days-label").textContent = t("days", { n: e.target.value }); });
$("hours").addEventListener("input", (e) => { $("hours-label").textContent = t("cityHours", { n: e.target.value }); });
// "Return" only makes sense once there is a start point
$("start").addEventListener("input", (e) => { $("return-row").hidden = !e.target.value.trim(); });
$("city").addEventListener("input", (e) => { $("btn-build").disabled = !e.target.value.trim(); });
$("city").addEventListener("keydown", (e) => { if (e.key === "Enter") buildPlan(); });
$("btn-build").addEventListener("click", buildPlan);
$("btn-settings").addEventListener("click", () => { renderMapsList(); show("settings"); });
$("btn-settings-back").addEventListener("click", goBack);
$("btn-cancel").addEventListener("click", backToForm);
$("btn-retry").addEventListener("click", buildPlan);
$("btn-error-back").addEventListener("click", backToForm);
$("btn-back").addEventListener("click", goBack);
$("sheet-close").addEventListener("click", closeSheet);
$("sheet-backdrop").addEventListener("click", closeSheet);
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeSheet(); });

// After a page reload the browser may still hold one of our entries: drop it
if (history.state?.view) history.replaceState(null, "");
applyUi();
applyLanguage();
show("form");

// Service worker: lets the phone "install" the site and open saved plans offline
if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js").catch(() => { /* optional feature */ });
}
