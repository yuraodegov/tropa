"use strict";
// Illustrated guide: real screenshots of the app with orange numbers on them,
// the same numbers in the captions. Pictures: /guide/<lang>/<name>.jpg.
//
// Section: { icon, title, lead, screens, tips }
//   screens: [picture name, [[number, text], ...]]; number 0 = caption without a number

const GUIDE = {
  ru: {
    tagline: "Маршрут по городу на карте: что смотреть, где поесть и сколько идти.",
    facts: ["Бесплатно", "Без регистрации", "Работает офлайн"],
    contents: "Что внутри", swipe: "Листай экраны вбок, нажми — откроется крупно",
    sections: [
      { icon: "📱", title: "Установить на iPhone", lead: "Открой адрес приложения в Safari.", screens: [
        ["ios1", [[1, "Нажми «Поделиться». Если кнопки не видно, она в меню ••• рядом с адресом."]]],
        ["ios2", [[2, "Пролистай список и выбери «На экран „Домой“», потом «Добавить»."]]],
        ["ios3", [[3, "Готово: открывай «Тропу» со значка, она запустится на весь экран."]]],
      ] },
      { icon: "🤖", title: "Установить на Android", lead: "Открой адрес приложения в Chrome.", screens: [
        ["and1", [[1, "Нажми ⋮ в углу экрана."]]],
        ["and2", [[2, "Выбери «Добавить на главный экран» или «Установить приложение»."]]],
        ["and3", [[3, "Значок «Тропа» появится на экране телефона."]]],
      ] },
      { icon: "🗺", title: "Построить маршрут", lead: "Нужны только город и время.", screens: [
        ["form", [[1, "Впиши город."], [2, "Выбери, сколько дней и сколько часов в день."], [3, "Нажми «Построить маршрут»."]]],
        ["plan", [[1, "Переключай дни."], [2, "Остановки на карте идут по порядку."], [3, "Нажми на остановку — откроется её карточка."]]],
        ["card", [[0, "Карточка: фото, описание и дорога в Google Maps. Здесь же можно убрать место из маршрута."]]],
      ], tips: ["Новый город строится 1–3 минуты, потом маршрут открывается сразу.",
        "Интересы можно не выбирать: покажем самое известное и еду по пути.",
        "«Шопинг» добавляет по пути торговые улицы, рынки, торговые центры и сувениры. Если выбрать только его (можно с «Едой»), получится прогулка по магазинам."] },
      { icon: "📌", title: "Добавить своё место", lead: "Например, Колизей во второй день.", screens: [
        ["find", [[1, "Открой маршрут и нажми «＋ Место»."], [2, "Выбери день."], [3, "Впиши название."], [4, "Нет в списке — нажми «Искать на карте»."]]],
        ["pick", [[5, "Нажми на найденное место, появится галочка."], [6, "Нажми «Перестроить маршрут»."]]],
        ["pinned", [[7, "Твоё место отмечено 📌 и останется в этом дне, остальное подстроится."]]],
      ] },
      { icon: "🚢", title: "Едешь из порта или отеля за городом", lead: "Дорога туда и обратно вычтется из времени.", screens: [
        ["port", [[1, "Впиши, откуда едешь: порт, вокзал или отель."], [2, "Поставь всё время, которое есть на день, вместе с дорогой."]]],
        ["road", [[3, "Видно, сколько ехать и сколько часов остаётся на сам город."]]],
      ] },
      { icon: "📥", title: "Без интернета", lead: "Скачай карту дома, по Wi-Fi.", screens: [
        ["offline", [[1, "На экране маршрута нажми «Скачать карту». Когда готово, будет «Карта есть офлайн»."]]],
        ["saved", [[1, "Готовые маршруты лежат внизу главного экрана, в «Моих маршрутах»."]]],
      ], tips: ["Хранится до 10 карт. Искать места и перестраивать маршрут можно только с интернетом.",
        "«🧭 Вести по маршруту» на карте ведёт по улицам и без интернета: GPS работает сам, а путь и повороты сохранены в маршруте. Свернул не туда — покажет направление и расстояние до остановки."] },
      { icon: "⚙️", title: "Настройки и друзья", lead: "Шестерёнка ⚙ на главном экране.", screens: [
        ["settings", [[1, "Отправь ссылку в WhatsApp, Telegram или SMS."], [2, "Выбери язык. Ниже — тема, цвет и размер текста."]]],
      ] },
    ],
    note: "Экраны установки нарисованы для примера: на твоём телефоне они могут немного отличаться.",
    credit: "Карта: OpenFreeMap © OpenMapTiles, данные OpenStreetMap. Фото и текст карточки: Википедия, CC BY-SA.",
  },
  en: {
    tagline: "A city route on a map: what to see, where to eat and how far to walk.",
    facts: ["Free", "No sign-up", "Works offline"],
    contents: "What's inside", swipe: "Swipe the screens sideways, tap one to enlarge",
    sections: [
      { icon: "📱", title: "Install on iPhone", lead: "Open the app's address in Safari.", screens: [
        ["ios1", [[1, "Tap Share. If you don't see it, it's in the ••• menu next to the address."]]],
        ["ios2", [[2, "Scroll the list, choose “Add to Home Screen”, then “Add”."]]],
        ["ios3", [[3, "Done: open Tropa from its icon and it runs full screen."]]],
      ] },
      { icon: "🤖", title: "Install on Android", lead: "Open the app's address in Chrome.", screens: [
        ["and1", [[1, "Tap ⋮ in the corner."]]],
        ["and2", [[2, "Choose “Add to Home screen” or “Install app”."]]],
        ["and3", [[3, "The Tropa icon appears on your home screen."]]],
      ] },
      { icon: "🗺", title: "Build a route", lead: "All it needs is a city and your time.", screens: [
        ["form", [[1, "Enter a city."], [2, "Choose the days and the hours per day."], [3, "Tap “Build route”."]]],
        ["plan", [[1, "Switch between days."], [2, "Stops are numbered in walking order."], [3, "Tap a stop to open its card."]]],
        ["card", [[0, "The card has a photo, a description and directions in Google Maps. You can also remove the place from the route here."]]],
      ], tips: ["A new city takes 1–3 minutes; after that the route opens at once.",
        "Interests are optional: without them you get the most famous places and food on the way.",
        "“Shopping” adds shopping streets, markets, malls and souvenir shops on the way. Pick it alone (Food is fine too) for a shopping walk."] },
      { icon: "📌", title: "Add your own place", lead: "For example, the Colosseum on day two.", screens: [
        ["find", [[1, "Open a route and tap “＋ Place”."], [2, "Pick a day."], [3, "Type the name."], [4, "Not in the list? Tap “Search the map”."]]],
        ["pick", [[5, "Tap the place you found; a check mark appears."], [6, "Tap “Rebuild route”."]]],
        ["pinned", [[7, "Your place is marked 📌 and stays on that day; the rest adjusts."]]],
      ] },
      { icon: "🚢", title: "Coming from a port or a hotel out of town", lead: "The trip there and back is taken out of your time.", screens: [
        ["port", [[1, "Enter where you start: a port, a station or a hotel."], [2, "Set all the time you have that day, travel included."]]],
        ["road", [[3, "See how long the trip takes and how many hours are left for the city."]]],
      ] },
      { icon: "📥", title: "Without internet", lead: "Download the map at home, on Wi-Fi.", screens: [
        ["offline", [[1, "On the route screen tap “Download map”. When it's ready you'll see “Map available offline”."]]],
        ["saved", [[1, "Finished routes are at the bottom of the main screen, under “My routes”."]]],
      ], tips: ["Up to 10 maps are kept. Searching for places and rebuilding a route need the internet.",
        "“🧭 Guide me” on the map leads you along the streets even without internet: GPS works on its own, and the path and turns are saved with the route. Took a wrong turn? It shows the direction and distance to the stop."] },
      { icon: "⚙️", title: "Settings and friends", lead: "The ⚙ gear on the main screen.", screens: [
        ["settings", [[1, "Send the link via WhatsApp, Telegram or SMS."], [2, "Choose a language. Theme, colour and text size are below."]]],
      ] },
    ],
    note: "The install screens are drawn as examples: your phone may look slightly different.",
    credit: "Map: OpenFreeMap © OpenMapTiles, data from OpenStreetMap. Card photo and text: Wikipedia, CC BY-SA.",
  },
  he: {
    tagline: "מסלול בעיר על המפה: מה לראות, איפה לאכול וכמה ללכת.",
    facts: ["בחינם", "בלי הרשמה", "עובד אופליין"],
    contents: "מה במדריך", swipe: "גלול את המסכים לצדדים, הקשה מגדילה",
    sections: [
      { icon: "📱", title: "התקנה ב-iPhone", lead: "פתח את כתובת האפליקציה ב-Safari.", screens: [
        ["ios1", [[1, "הקש על כפתור השיתוף. אם הוא לא מופיע, הוא בתפריט ••• ליד הכתובת."]]],
        ["ios2", [[2, "גלול ברשימה, בחר „הוספה למסך הבית” ואז „הוסף”."]]],
        ["ios3", [[3, "זהו: פתח את Tropa מהסמל, והיא תעלה במסך מלא."]]],
      ] },
      { icon: "🤖", title: "התקנה ב-Android", lead: "פתח את כתובת האפליקציה ב-Chrome.", screens: [
        ["and1", [[1, "הקש על ⋮ בפינת המסך."]]],
        ["and2", [[2, "בחר „הוספה למסך הבית” או „התקנת אפליקציה”."]]],
        ["and3", [[3, "הסמל של Tropa יופיע במסך הבית."]]],
      ] },
      { icon: "🗺", title: "בניית מסלול", lead: "צריך רק עיר וזמן.", screens: [
        ["form", [[1, "הזן עיר."], [2, "בחר כמה ימים וכמה שעות ביום."], [3, "הקש „בנה מסלול”."]]],
        ["plan", [[1, "מעבר בין הימים."], [2, "העצירות על המפה ממוספרות לפי הסדר."], [3, "הקש על עצירה כדי לפתוח את הכרטיס שלה."]]],
        ["card", [[0, "בכרטיס: תמונה, תיאור וניווט ב-Google Maps. כאן גם אפשר להסיר את המקום מהמסלול."]]],
      ], tips: ["עיר חדשה נבנית תוך 1–3 דקות, ואחר כך המסלול נפתח מיד.",
        "תחומי עניין הם לא חובה: בלעדיהם יוצגו המקומות המפורסמים ואוכל בדרך.",
        "„קניות” מוסיף בדרך רחובות קניות, שווקים, קניונים וחנויות מזכרות. אם בוחרים רק אותו (אפשר גם עם „אוכל”), מקבלים סיור קניות."] },
      { icon: "📌", title: "הוספת מקום משלך", lead: "למשל, הקולוסיאום ביום השני.", screens: [
        ["find", [[1, "פתח מסלול והקש „＋ מקום”."], [2, "בחר יום."], [3, "הקלד את השם."], [4, "לא ברשימה? הקש על החיפוש במפה."]]],
        ["pick", [[5, "הקש על המקום שנמצא, ויופיע סימן ✓."], [6, "הקש „בנה מסלול מחדש”."]]],
        ["pinned", [[7, "המקום שלך מסומן 📌 ונשאר ביום הזה, והשאר מותאם סביבו."]]],
      ] },
      { icon: "🚢", title: "יוצאים מנמל או ממלון מחוץ לעיר", lead: "הנסיעה הלוך וחזור יורדת מהזמן.", screens: [
        ["port", [[1, "הזן מאיפה יוצאים: נמל, תחנה או מלון."], [2, "קבע את כל הזמן שיש לך באותו יום, כולל הנסיעה."]]],
        ["road", [[3, "רואים כמה זמן נוסעים וכמה שעות נשארות לעיר."]]],
      ] },
      { icon: "📥", title: "בלי אינטרנט", lead: "הורד את המפה בבית, ב-Wi-Fi.", screens: [
        ["offline", [[1, "במסך המסלול הקש „הורד מפה”. בסיום יופיע „המפה זמינה אופליין”."]]],
        ["saved", [[1, "המסלולים המוכנים נמצאים בתחתית המסך הראשי, ב„המסלולים שלי”."]]],
      ], tips: ["נשמרות עד 10 מפות. חיפוש מקומות ובנייה מחדש דורשים אינטרנט.",
        "„🧭 נווט במסלול” במפה מוביל ברחובות גם בלי אינטרנט: ה-GPS עובד לבד, והדרך והפניות שמורות במסלול. פנית לא נכון? יוצגו הכיוון והמרחק לעצירה."] },
      { icon: "⚙️", title: "הגדרות וחברים", lead: "גלגל השיניים ⚙ במסך הראשי.", screens: [
        ["settings", [[1, "שלח את הקישור בוואטסאפ, בטלגרם או ב-SMS."], [2, "בחר שפה. למטה: ערכת נושא, צבע וגודל טקסט."]]],
      ] },
    ],
    note: "מסכי ההתקנה מצוירים לדוגמה: בטלפון שלך הם עשויים להיראות מעט אחרת.",
    credit: "מפה: OpenFreeMap © OpenMapTiles, נתונים מ-OpenStreetMap. תמונה וטקסט בכרטיס: ויקיפדיה, CC BY-SA.",
  },
};

function renderGuide() {
  const g = GUIDE[lang] ?? GUIDE.en;
  const box = $("guide-body");
  box.replaceChildren();

  // Cover: what it is and the address to type on another phone
  const cover = el("section", "g-cover");
  const logo = el("img", "g-logo");
  logo.src = "/icons/icon-512.png";
  logo.alt = "";
  const facts = el("div", "g-facts");
  for (const fact of g.facts) facts.append(el("span", null, fact));
  cover.append(logo, el("h2", null, t("appName")), el("p", null, g.tagline), facts,
    el("div", "addr", location.origin.replace(/^https?:\/\//, "")));
  box.append(cover);

  // Contents: tap to jump to a section
  const toc = el("nav", "g-toc");
  toc.append(el("h3", null, g.contents));
  box.append(toc);

  g.sections.forEach((s, i) => {
    const section = el("section", "g-sec");
    const jump = el("button", null);
    jump.type = "button";
    jump.append(el("span", "g-ico", s.icon), el("span", null, s.title));
    jump.addEventListener("click", () => section.scrollIntoView({ behavior: "smooth" }));
    toc.append(jump);

    const head = el("div", "g-head");
    head.append(el("span", "g-num", String(i + 1)), el("h2", null, s.title));
    section.append(head, el("p", "g-lead", s.lead));
    const strip = el("div", s.screens.length > 1 ? "g-strip" : "g-strip one");
    for (const [name, captions] of s.screens) strip.append(guideScreen(name, captions, s.title));
    section.append(strip);
    if (i === 0) section.append(el("p", "g-swipe", `↔ ${g.swipe}`));
    for (const tip of s.tips ?? []) section.append(el("p", "g-tip", `💡 ${tip}`));
    box.append(section);
  });

  const share = el("button", "btn primary", t("shareButton"));
  share.type = "button";
  share.addEventListener("click", shareApp);
  box.append(share, el("p", "credit", `${g.note} ${g.credit}`));
}

function guideScreen(name, captions, title) {
  const fig = el("figure", "g-shot");
  const img = el("img");
  img.src = `/guide/${GUIDE[lang] ? lang : "en"}/${name}.jpg`;
  img.alt = `${title}: ${captions.map((c) => c[1]).join(" ")}`;
  img.width = 480;   // real size: the page does not jump while pictures load
  img.height = 960;
  img.loading = "lazy";
  const open = el("button", "g-open");
  open.type = "button";
  open.append(img);
  open.addEventListener("click", () => zoomScreen(img));
  const text = el("figcaption");
  for (const [n, caption] of captions) {
    const row = el("div", "g-step");
    if (n) row.append(el("b", null, String(n)));
    row.append(el("span", null, caption));
    text.append(row);
  }
  fig.append(open, text);
  return fig;
}

/** One screenshot over the whole screen; a tap anywhere or Escape closes it. */
function zoomScreen(img) {
  const layer = el("button", "g-zoom");
  layer.type = "button";
  layer.setAttribute("aria-label", t("close"));
  const big = el("img");
  big.src = img.src;
  big.alt = img.alt;
  layer.append(big);
  const close = () => {
    layer.remove();
    document.removeEventListener("keydown", onKey);
    window.removeEventListener("popstate", close);
  };
  const onKey = (e) => { if (e.key === "Escape") close(); };
  layer.addEventListener("click", close);
  document.addEventListener("keydown", onKey);
  window.addEventListener("popstate", close);
  document.body.append(layer);
  layer.focus();
}
