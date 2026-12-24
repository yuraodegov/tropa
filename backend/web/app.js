// Tropa web client. Same screens as the Android app: form -> loading -> plan (map + list).
// Plain JavaScript, no build step: edit, refresh the browser, done.
"use strict";

// ---------------------------------------------------------------------------
// Config
// ---------------------------------------------------------------------------

// Same server that serves this page, so no address to configure
const API_PLAN = "/plan";
const API_INFO = "/place-info";
const API_SEARCH = "/search-place";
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
  shop: "🛍",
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
    c_shop: "Магазин",
    addShort: "＋ Место", addTitle: "Добавить место",
    addHint: "Найди место по названию: Лувр, Эйфелева башня, рынок, магазин. Добавленные места 📌 всегда останутся в выбранном дне, а остальное подстроится под время.",
    addWhichDay: "В какой день", addSearchPh: "Название места",
    addSearching: "Ищу…", addNothing: "Ничего не нашлось. Попробуй по-английски или на местном языке.",
    addOffline: "Для поиска нужен интернет.", addSearchFail: "Поиск сейчас не работает. Попробуй позже.",
    addCityPlace: "Известное место города", addPinned: "Добавлено тобой",
    rebuild: "Перестроить маршрут", rebuildFail: "Маршрут не перестроился: {msg}",
    removeStop: "Убрать из маршрута", removeConfirm: "Убрать «{name}» и перестроить маршрут?",
    w_pinned: "Места, которые ты добавил, вместе занимают больше времени, чем есть на день. День получится длиннее — убери что-нибудь или добавь часов.",
    guideTitle: "Как пользоваться", guideHint: "Как установить приложение на телефон и как с ним работать.",
    guideOpen: "Открыть инструкцию",
    shareTitle: "Рассказать друзьям", shareHint: "Понравилось? Отправь ссылку друзьям и родным в WhatsApp, Telegram или SMS.",
    shareButton: "📤 Поделиться приложением",
    shareText: "Попробуй «Тропу» — бесплатный планировщик прогулок по городу: маршрут по дням на карте, главные достопримечательности и кафе по пути. Работает в браузере, можно добавить на экран телефона.",
    shareCopied: "Ссылка скопирована — вставь её в сообщение",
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
    c_shop: "Shop",
    addShort: "＋ Place", addTitle: "Add a place",
    addHint: "Find a place by name: the Louvre, the Eiffel Tower, a market, a shop. Places you add 📌 always stay on the day you choose; the rest of the day adjusts to the time.",
    addWhichDay: "Which day", addSearchPh: "Place name",
    addSearching: "Searching…", addNothing: "Nothing found. Try English or the local language.",
    addOffline: "Search needs the internet.", addSearchFail: "Search isn't working right now. Try again later.",
    addCityPlace: "Well-known place in the city", addPinned: "Added by you",
    rebuild: "Rebuild route", rebuildFail: "The route wasn't rebuilt: {msg}",
    removeStop: "Remove from route", removeConfirm: "Remove “{name}” and rebuild the route?",
    w_pinned: "The places you added take longer together than the time you have per day. The day will run longer — remove one or add hours.",
    guideTitle: "How to use", guideHint: "How to install the app on your phone and how to use it.",
    guideOpen: "Open the guide",
    shareTitle: "Tell your friends", shareHint: "Like it? Send the link to friends and family via WhatsApp, Telegram or SMS.",
    shareButton: "📤 Share the app",
    shareText: "Try Tropa, a free city walk planner: a day-by-day route on a map with the main sights and cafés on the way. Works in the browser, and you can add it to your phone's home screen.",
    shareCopied: "Link copied — paste it into a message",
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
    c_shop: "חנות",
    addShort: "＋ מקום", addTitle: "הוספת מקום",
    addHint: "חפש מקום לפי שם: הלובר, מגדל אייפל, שוק, חנות. מקומות שהוספת 📌 תמיד יישארו ביום שבחרת, ושאר היום יותאם לזמן.",
    addWhichDay: "באיזה יום", addSearchPh: "שם המקום",
    addSearching: "מחפש…", addNothing: "לא נמצא דבר. נסה באנגלית או בשפה המקומית.",
    addOffline: "לחיפוש צריך אינטרנט.", addSearchFail: "החיפוש לא עובד כרגע. נסה שוב מאוחר יותר.",
    addCityPlace: "מקום מוכר בעיר", addPinned: "הוספת בעצמך",
    rebuild: "בנה מסלול מחדש", rebuildFail: "המסלול לא נבנה מחדש: {msg}",
    removeStop: "הסר מהמסלול", removeConfirm: "להסיר את „{name}” ולבנות את המסלול מחדש?",
    w_pinned: "המקומות שהוספת לוקחים יחד יותר זמן ממה שיש לך ביום. היום יתארך — הסר משהו או הוסף שעות.",
    guideTitle: "איך משתמשים", guideHint: "איך מתקינים את האפליקציה בטלפון ואיך עובדים איתה.",
    guideOpen: "לפתיחת המדריך",
    shareTitle: "ספרו לחברים", shareHint: "אהבת? שלח את הקישור לחברים ולמשפחה בוואטסאפ, בטלגרם או ב-SMS.",
    shareButton: "📤 שיתוף האפליקציה",
    shareText: "נסו את Tropa — מתכנן טיולים רגליים בעיר בחינם: מסלול לפי ימים על המפה, האתרים המרכזיים ובתי קפה בדרך. עובד בדפדפן, ואפשר להוסיף אותו למסך הבית בטלפון.",
    shareCopied: "הקישור הועתק — הדבק אותו בהודעה",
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
const WARNING_KEYS = {
  food_unavailable: "w_food", sights_unavailable: "w_sights", pinned_over_time: "w_pinned",
};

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
  if (!$("view-guide").hidden) renderGuide();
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
  /** Rebuilt plan replaces the saved one: same id, so its offline map stays attached. */
  update(id, plan) {
    const list = this.list();
    const i = list.findIndex((p) => p.id === id);
    if (i < 0) return this.save(plan);
    list[i] = { ...list[i], savedAt: Date.now(), plan };
    this.write(list);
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
  rebuilding: false,  // the running request rebuilds the plan on screen (Cancel goes back to it)
  rebuildError: "",   // shown on top of the plan after a failed rebuild
};

const VIEWS = ["form", "settings", "guide", "loading", "error", "plan"];

function show(view) {
  for (const v of VIEWS) $(`view-${v}`).hidden = v !== view;
  // Browser "back" returns to the form instead of leaving the site
  if ((view === "plan" || view === "settings" || view === "guide") && history.state?.view !== view) {
    history.pushState({ view }, "");
  }
  if (view === "plan" && map) map.resize(); // the map was hidden, its size is stale
}

window.addEventListener("popstate", () => {
  // Back from the guide returns to the settings it was opened from
  if (!$("view-guide").hidden) { show("settings"); return; }
  if ($("view-form").hidden) backToForm();
});

function backToForm() {
  closeSheet();
  closeAddSheet();
  state.rebuilding = false;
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
  state.rebuildError = "";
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

  if (state.rebuildError) box.append(el("div", "notice", state.rebuildError));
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
    const name = el("div", "name", `${CATEGORY_EMOJI[category]} ${stop.place.name}`);
    if (isPinned(stop.place.id)) name.append(el("span", "pin", " 📌"));
    body.append(name);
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

  // Remove this stop and rebuild (needs the server; the button says what it does)
  const remove = el("button", "btn danger small", t("removeStop"));
  remove.type = "button";
  remove.addEventListener("click", () => {
    if (!confirm(t("removeConfirm", { name: place.name }))) return;
    closeSheet();
    removeStop(place.id);
  });
  links.append(remove);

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
// Add a place / change hours, then rebuild the plan on screen.
// Pinned places stay on their day whatever their rating; the server fills the
// rest of the day around them within the hours. Needs the server (not offline).
// ---------------------------------------------------------------------------

const SEARCH_DELAY_MS = 350;   // wait for a pause in typing before asking the server
const SEARCH_MIN_CHARS = 2;

/** What the plan on screen was built from. Plans saved before v0.4 have no `request`:
 *  rebuild them from what the plan itself tells (the hours were not saved: 8). */
function planRequest(plan) {
  if (plan.request) return plan.request;
  return {
    city: plan.city, days: plan.days.length, interests: [], hours: 8,
    start: plan.transfer?.from_name ?? null, return_to_start: plan.transfer?.round_trip ?? true,
    pinned: [], excluded: [],
  };
}

function isPinned(placeId) {
  return (state.plan?.request?.pinned ?? []).some((p) => p.place.id === placeId);
}

// Changes collected in the sheet; nothing is sent until "Rebuild"
const draft = { day: 1, hours: 8, pinned: [] };
let searchTimer = null;
let searchAbort = null;

function openAddSheet() {
  const req = planRequest(state.plan);
  draft.day = state.dayIndex + 1;
  draft.hours = req.hours;
  draft.pinned = (req.pinned ?? []).map((p) => ({ day: p.day, place: p.place }));
  $("add-q").value = "";
  $("add-results").replaceChildren();
  setSearchStatus("");
  $("add-hours").value = String(draft.hours);
  renderAddDays();
  renderAddHours();
  renderPins();
  renderRebuildButton();
  $("add-sheet").hidden = false;
  document.querySelector("#add-sheet .sheet-panel").scrollTop = 0;
}

function closeAddSheet() {
  clearTimeout(searchTimer);
  searchAbort?.abort();
  $("add-sheet").hidden = true;
}

function renderAddDays() {
  const days = state.plan.days.length;
  $("add-days-field").hidden = days < 2;
  const box = $("add-days");
  box.replaceChildren();
  for (let n = 1; n <= days; n++) {
    const chip = el("button", "chip" + (n === draft.day ? " on" : ""), t("dayTab", { n }));
    chip.type = "button";
    chip.addEventListener("click", () => { draft.day = n; renderAddDays(); });
    box.append(chip);
  }
}

function renderAddHours() {
  $("add-hours-label").textContent = t("cityHours", { n: draft.hours });
}

/** "Rebuild" is active only when something differs from the plan on screen. */
function renderRebuildButton() {
  const req = planRequest(state.plan);
  const key = (pins) => pins.map((p) => `${p.day}:${p.place.id}`).sort().join("|");
  const changed = draft.hours !== req.hours || key(draft.pinned) !== key(req.pinned ?? []);
  $("add-rebuild").disabled = !changed;
}

function renderPins() {
  $("add-pins-field").hidden = draft.pinned.length === 0;
  const box = $("add-pins");
  box.replaceChildren();
  for (const pin of draft.pinned) {
    const item = el("div", "saved-item");
    const text = el("div", "grow");
    const category = CATEGORY_EMOJI[pin.place.category] ? pin.place.category : "sight";
    text.append(el("div", "city", `${CATEGORY_EMOJI[category]} ${pin.place.name}`));
    text.append(el("div", "sub", t("dayTab", { n: pin.day })));
    const del = el("button", "icon-btn", "✕");
    del.setAttribute("aria-label", t("del"));
    del.addEventListener("click", () => {
      draft.pinned = draft.pinned.filter((p) => p !== pin);
      renderPins();
      renderResultMarks();
      renderRebuildButton();
    });
    item.append(text, del);
    box.append(item);
  }
}

function setSearchStatus(text) {
  $("add-status").textContent = text;
  $("add-status").hidden = !text;
}

function onSearchInput() {
  clearTimeout(searchTimer);
  const q = $("add-q").value.trim();
  if (q.length < SEARCH_MIN_CHARS) {
    searchAbort?.abort();
    $("add-results").replaceChildren();
    setSearchStatus("");
    return;
  }
  searchTimer = setTimeout(() => searchPlaces(q), SEARCH_DELAY_MS);
}

async function searchPlaces(q) {
  if (!navigator.onLine) { setSearchStatus(t("addOffline")); return; }
  searchAbort?.abort();
  const abort = new AbortController();
  searchAbort = abort;
  setSearchStatus(t("addSearching"));
  const plan = state.plan;
  const params = new URLSearchParams({
    q, city: plan.city, lat: plan.center_lat, lon: plan.center_lon, lang,
  });
  try {
    const resp = await fetch(`${API_SEARCH}?${params}`, { signal: abort.signal });
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const hits = await resp.json();
    if (searchAbort !== abort) return; // a newer search is running
    renderResults(hits);
    setSearchStatus(hits.length ? "" : t("addNothing"));
  } catch (err) {
    if (err.name === "AbortError") return;
    setSearchStatus(navigator.onLine ? t("addSearchFail") : t("addOffline"));
  }
}

function renderResults(hits) {
  const box = $("add-results");
  box.replaceChildren();
  for (const hit of hits) {
    const place = hit.place;
    const category = CATEGORY_EMOJI[place.category] ? place.category : "sight";
    const row = el("button", "result");
    row.type = "button";
    row.dataset.id = place.id;
    const text = el("div", "grow");
    text.append(el("div", "name", `${CATEGORY_EMOJI[category]} ${place.name}`));
    const sub = [t(`c_${category}`), hit.source === "city" ? t("addCityPlace") : hit.subtitle]
      .filter(Boolean).join(" · ");
    text.append(el("div", "sub", sub));
    row.append(text, el("span", "plus", "+"));
    row.addEventListener("click", () => {
      // Tap again = take it back; the same place on another day moves there
      const had = draft.pinned.find((p) => p.place.id === place.id);
      draft.pinned = draft.pinned.filter((p) => p.place.id !== place.id);
      if (!had || had.day !== draft.day) draft.pinned.push({ day: draft.day, place });
      renderPins();
      renderResultMarks();
      renderRebuildButton();
    });
    box.append(row);
  }
  renderResultMarks();
}

function renderResultMarks() {
  document.querySelectorAll("#add-results .result").forEach((row) => {
    const on = draft.pinned.some((p) => p.place.id === row.dataset.id);
    row.classList.toggle("on", on);
    row.querySelector(".plus").textContent = on ? "✓" : "+";
  });
}

function rebuildFromDraft() {
  closeAddSheet();
  rebuildPlan({ hours: draft.hours, pinned: draft.pinned }, draft.day - 1);
}

function removeStop(placeId) {
  const req = planRequest(state.plan);
  const pinned = (req.pinned ?? []).filter((p) => p.place.id !== placeId);
  // A pinned place is only unpinned; anything else is excluded from the next plans
  const excluded = pinned.length !== (req.pinned ?? []).length
    ? req.excluded ?? [] : [...new Set([...(req.excluded ?? []), placeId])];
  rebuildPlan({ pinned, excluded }, state.dayIndex);
}

/** Ask the server for the plan again with the changes; the saved plan is replaced. */
async function rebuildPlan(changes, dayIndex) {
  const id = state.planId;
  const body = { ...planRequest(state.plan), ...changes, lang };
  state.abort?.abort();
  const abort = new AbortController();
  state.abort = abort;
  state.rebuilding = true;
  state.rebuildError = "";
  const timer = setTimeout(() => abort.abort(), REQUEST_TIMEOUT_MS);
  show("loading");
  try {
    const resp = await fetch(API_PLAN, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal: abort.signal,
    });
    const plan = await resp.json().catch(() => ({ statusText: resp.statusText }));
    if (!resp.ok) throw Object.assign(new Error("http"), { status: resp.status, body: plan });
    openPlan(plan, id ? store.update(id, plan) : store.save(plan));
    if (dayIndex > 0 && dayIndex < plan.days.length) {
      state.dayIndex = dayIndex;
      renderTabs();
      renderDay();
    }
  } catch (err) {
    if (state.abort !== abort) return; // cancelled
    let msg = t("e_network");
    if (err.status) msg = errorText(err.status, err.body);
    else if (err.name === "AbortError") msg = t("e_timeout");
    state.rebuildError = t("rebuildFail", { msg });
    show("plan");
    renderDay();
  } finally {
    clearTimeout(timer);
    if (state.abort === abort) { state.abort = null; state.rebuilding = false; }
  }
}

function cancelRebuild() {
  const running = state.abort;
  state.abort = null;
  state.rebuilding = false;
  running?.abort();
  show("plan");
  renderDay();
}

// ---------------------------------------------------------------------------
// Share the app's link (same as in the family budget app): the phone's share
// menu (WhatsApp, Telegram, SMS...), or copy the link where there is none.
// ---------------------------------------------------------------------------

async function shareApp() {
  const url = `${location.origin}/`;   // follows a future domain change by itself
  const text = t("shareText");
  if (navigator.share) {
    try {
      await navigator.share({ title: t("appName"), text, url });
    } catch { /* the share menu was closed: nothing to do */ }
    return;
  }
  try {
    await navigator.clipboard.writeText(`${text} ${url}`);
    toast(t("shareCopied"));
  } catch {
    toast(url); // no clipboard either: at least show the link
  }
}

let toastTimer = null;
function toast(text) {
  let node = $("toast");
  if (!node) {
    node = el("div", "toast");
    node.id = "toast";
    node.setAttribute("role", "status");
    document.body.append(node);
  }
  node.textContent = text;
  node.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { node.hidden = true; }, 3500);
}

// ---------------------------------------------------------------------------
// Guide: how to install the web app on a phone and how to use it.
// [heading, [paragraphs]]; a paragraph that is an array is a numbered list.
// ---------------------------------------------------------------------------

const GUIDE = {
  ru: [
    ["Что это", ["«Тропа» строит пешеходный маршрут по городу на нужное число дней: самые известные места, кафе и рестораны по пути, порядок без лишней ходьбы. Всё бесплатно, регистрация не нужна."]],
    ["Установить на iPhone", [[
      "Открой адрес приложения в Safari (именно в Safari).",
      "Нажми кнопку «Поделиться» — квадрат со стрелкой вверх внизу экрана.",
      "Пролистай вниз и выбери «На экран „Домой“», затем «Добавить».",
      "На экране появится значок «Тропа». Открывай приложение с него: оно запускается на весь экран, как обычное.",
    ]]],
    ["Установить на Android", [[
      "Открой адрес приложения в Chrome.",
      "Нажми меню ⋮ в правом верхнем углу.",
      "Выбери «Установить приложение» или «Добавить на главный экран».",
      "Значок «Тропа» появится среди приложений.",
    ]]],
    ["Построить маршрут", [
      "Впиши город, выбери число дней и сколько часов в день у тебя на город. Интересы можно не выбирать — тогда будут самые известные места и еда по пути.",
      "Если едешь из порта, с вокзала или из отеля за городом, впиши это место: дорога туда и обратно вычтется из времени.",
      "Первый маршрут по новому городу строится 1–3 минуты: бесплатный сервер просыпается и собирает места. Готовый маршрут сохраняется в «Мои маршруты».",
    ]],
    ["Добавить своё место", [[
      "На экране маршрута нажми «＋ Место».",
      "Выбери день и найди место по названию: Лувр, Колизей, рынок, магазин.",
      "Нажми на место, чтобы добавить его (можно несколько). Здесь же можно поменять часы на день.",
      "Нажми «Перестроить маршрут». Твои места 📌 останутся в выбранном дне, остальное подберётся под оставшееся время.",
    ], "Убрать место из маршрута: открой его карточку и нажми «Убрать из маршрута»."]],
    ["В городе", [
      "Карта показывает остановки дня по номерам. Кнопка с прицелом на карте включает твоё местоположение, а внизу видно, сколько идти до выбранной остановки.",
      "«Маршрут в Google Maps» открывает навигацию до места. Нажми на остановку — откроется фото и описание из Википедии.",
    ]],
    ["Без интернета", [
      "Сохранённые маршруты открываются без интернета. Кнопка «📥 Скачать карту» на экране маршрута сохраняет карту района на телефоне: можно хранить до 10 карт.",
      "Перестроить маршрут или искать места можно только с интернетом.",
    ]],
    ["Поделиться", ["В настройках есть кнопка «📤 Поделиться приложением»: отправь ссылку друзьям в WhatsApp, Telegram или SMS."]],
  ],
  en: [
    ["What it is", ["Tropa plans a walking route through a city for the days you have: the most famous places, cafés and restaurants on the way, in an order without extra walking. Free, no sign-up."]],
    ["Install on iPhone", [[
      "Open the app's address in Safari (it has to be Safari).",
      "Tap the Share button — the square with an arrow at the bottom of the screen.",
      "Scroll down, choose “Add to Home Screen”, then “Add”.",
      "A Tropa icon appears on your home screen. Open the app from it: it runs full screen like any other app.",
    ]]],
    ["Install on Android", [[
      "Open the app's address in Chrome.",
      "Tap the ⋮ menu in the top corner.",
      "Choose “Install app” or “Add to Home screen”.",
      "The Tropa icon appears with your apps.",
    ]]],
    ["Build a route", [
      "Enter a city, pick the number of days and how many hours a day you have. Interests are optional — without them you get the most famous places and food on the way.",
      "Coming from a port, a station or a hotel out of town? Enter it: the trip there and back is taken out of your time.",
      "The first route for a new city takes 1–3 minutes: the free server wakes up and collects places. Finished routes are saved under “My routes”.",
    ]],
    ["Add your own place", [[
      "On the route screen tap “＋ Place”.",
      "Pick a day and find a place by name: the Louvre, the Colosseum, a market, a shop.",
      "Tap a place to add it (you can add several). You can change the hours per day here too.",
      "Tap “Rebuild route”. Your places 📌 stay on the chosen day; the rest is fitted into the time left.",
    ], "To remove a stop, open its card and tap “Remove from route”."]],
    ["In the city", [
      "The map shows the day's stops by number. The target button on the map turns on your location, and the bar at the bottom shows how far the selected stop is.",
      "“Directions in Google Maps” opens navigation to the place. Tap a stop to see a photo and a Wikipedia description.",
    ]],
    ["Without internet", [
      "Saved routes open without internet. “📥 Download map” on the route screen keeps the area's map on your phone: up to 10 maps.",
      "Rebuilding a route and searching for places need the internet.",
    ]],
    ["Share", ["Settings has a “📤 Share the app” button: send the link to friends via WhatsApp, Telegram or SMS."]],
  ],
  he: [
    ["מה זה", ["Tropa בונה מסלול הליכה בעיר למספר הימים שיש לך: המקומות המפורסמים ביותר, בתי קפה ומסעדות בדרך, בסדר בלי הליכה מיותרת. בחינם, בלי הרשמה."]],
    ["התקנה ב-iPhone", [[
      "פתח את כתובת האפליקציה ב-Safari (דווקא ב-Safari).",
      "הקש על כפתור השיתוף — הריבוע עם החץ למעלה בתחתית המסך.",
      "גלול למטה, בחר „הוסף למסך הבית” ואז „הוסף”.",
      "הסמל של Tropa יופיע במסך הבית. פתח את האפליקציה ממנו: היא נפתחת במסך מלא כמו כל אפליקציה.",
    ]]],
    ["התקנה ב-Android", [[
      "פתח את כתובת האפליקציה ב-Chrome.",
      "הקש על התפריט ⋮ בפינה העליונה.",
      "בחר „התקנת אפליקציה” או „הוספה למסך הבית”.",
      "הסמל של Tropa יופיע בין האפליקציות.",
    ]]],
    ["בניית מסלול", [
      "הזן עיר, בחר מספר ימים וכמה שעות ביום יש לך לעיר. תחומי עניין לא חובה — בלעדיהם יוצגו המקומות המפורסמים ואוכל בדרך.",
      "יוצאים מנמל, מתחנה או ממלון מחוץ לעיר? הזן את המקום: הנסיעה הלוך וחזור תורד מהזמן.",
      "המסלול הראשון בעיר חדשה נבנה תוך 1–3 דקות: השרת החינמי מתעורר ואוסף מקומות. מסלולים מוכנים נשמרים ב„המסלולים שלי”.",
    ]],
    ["הוספת מקום משלך", [[
      "במסך המסלול הקש „＋ מקום”.",
      "בחר יום וחפש מקום לפי שם: הלובר, הקולוסיאום, שוק, חנות.",
      "הקש על מקום כדי להוסיף אותו (אפשר כמה). כאן אפשר גם לשנות את השעות ביום.",
      "הקש „בנה מסלול מחדש”. המקומות שלך 📌 יישארו ביום שבחרת, והשאר יותאם לזמן שנותר.",
    ], "כדי להסיר עצירה, פתח את הכרטיס שלה והקש „הסר מהמסלול”."]],
    ["בעיר", [
      "המפה מציגה את עצירות היום לפי מספרים. כפתור המיקום במפה מפעיל את המיקום שלך, והפס למטה מראה כמה ללכת עד העצירה שנבחרה.",
      "„ניווט ב-Google Maps” פותח ניווט אל המקום. הקש על עצירה כדי לראות תמונה ותיאור מוויקיפדיה.",
    ]],
    ["בלי אינטרנט", [
      "מסלולים שמורים נפתחים בלי אינטרנט. „📥 הורד מפה” במסך המסלול שומר את מפת האזור בטלפון: עד 10 מפות.",
      "בנייה מחדש של מסלול וחיפוש מקומות דורשים אינטרנט.",
    ]],
    ["שיתוף", ["בהגדרות יש כפתור „📤 שיתוף האפליקציה”: שלח את הקישור לחברים בוואטסאפ, בטלגרם או ב-SMS."]],
  ],
};

function renderGuide() {
  const box = $("guide-body");
  box.replaceChildren();
  // The address to type on another phone: the one this page was opened from
  box.append(el("div", "addr", location.origin.replace(/^https?:\/\//, "")));
  for (const [heading, parts] of GUIDE[lang] ?? GUIDE.en) {
    const section = el("section");
    section.append(el("h2", null, heading));
    for (const part of parts) {
      if (Array.isArray(part)) {
        const list = el("ol");
        for (const item of part) list.append(el("li", null, item));
        section.append(list);
      } else {
        section.append(el("p", null, part));
      }
    }
    box.append(section);
  }
  const share = el("button", "btn primary", t("shareButton"));
  share.type = "button";
  share.addEventListener("click", shareApp);
  box.append(share);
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
$("btn-cancel").addEventListener("click", () => (state.rebuilding ? cancelRebuild() : backToForm()));
$("btn-retry").addEventListener("click", buildPlan);
$("btn-error-back").addEventListener("click", backToForm);
$("btn-back").addEventListener("click", goBack);
$("sheet-close").addEventListener("click", closeSheet);
$("btn-add").addEventListener("click", openAddSheet);
$("add-close").addEventListener("click", closeAddSheet);
$("add-backdrop").addEventListener("click", closeAddSheet);
$("add-rebuild").addEventListener("click", rebuildFromDraft);
$("add-q").addEventListener("input", onSearchInput);
$("add-hours").addEventListener("input", (e) => {
  draft.hours = Number(e.target.value);
  renderAddHours();
  renderRebuildButton();
});
$("btn-guide").addEventListener("click", () => { renderGuide(); show("guide"); });
$("btn-guide-back").addEventListener("click", () => history.back());
$("btn-share").addEventListener("click", shareApp);
$("btn-share-form").addEventListener("click", shareApp);
$("sheet-backdrop").addEventListener("click", closeSheet);
document.addEventListener("keydown", (e) => { if (e.key === "Escape") { closeSheet(); closeAddSheet(); } });

// After a page reload the browser may still hold one of our entries: drop it
if (history.state?.view) history.replaceState(null, "");
applyUi();
applyLanguage();
show("form");

// Service worker: lets the phone "install" the site and open saved plans offline
if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js").catch(() => { /* optional feature */ });
}
