// Виджет «Следующая пара» для Scriptable.
// Расписание берётся из schedule.json, который GitHub Actions собирает из бота @DACTE_SCS_Bot.

// GitHub API serves the file without the 5-minute raw CDN cache; raw is the fallback.
const DATA_URLS = [
  "https://api.github.com/repos/phips3993/Claude/contents/schedule.json?ref=schedule-data",
  "https://raw.githubusercontent.com/phips3993/Claude/schedule-data/schedule.json",
];
const CACHE = "schedule-widget.json";

const COLORS = {
  bgTop: new Color("#9a6421"),
  bgBottom: new Color("#5c3810"),
  text: Color.white(),
  dim: new Color("#ffffff", 0.62),
  accent: new Color("#ffc25c"),
  panel: new Color("#ffffff", 0.13),
  pill: new Color("#000000", 0.22),
  replace: new Color("#ff7a59"),
};

const ICONS = [
  [/іноземн|иностр/i, "🗣️"],
  [/укр.*мов|мова/i, "📝"],
  [/літерат|литерат/i, "📚"],
  [/матем|алгебр|геометр/i, "➗"],
  [/фізичн|фізкульт|физкульт/i, "⚽"],
  [/фізик|физик/i, "⚛️"],
  [/істор|истор/i, "🏛️"],
  [/англ/i, "🇬🇧"],
  [/німец|немец/i, "🇩🇪"],
  [/інформ|информ|програм|комп/i, "💻"],
  [/хімі|хими/i, "🧪"],
  [/біол|биол/i, "🧬"],
  [/географ/i, "🌍"],
  [/мистец|искус|культур/i, "🎨"],
  [/захист|оборон/i, "🎖️"],
  [/економ|эконом/i, "💰"],
  [/прав/i, "⚖️"],
  [/електр|енерг|электр|энерг/i, "⚡"],
  [/креслен|графі/i, "📐"],
];
const icon = (s) => (ICONS.find(([rx]) => rx.test(s || "")) || [0, "📖"])[1];

// ---------------------------------------------------------------- data
async function loadData() {
  const fm = FileManager.local();
  const path = fm.joinPath(fm.documentsDirectory(), CACHE);
  for (const url of DATA_URLS) {
    try {
      const req = new Request(url);
      req.timeoutInterval = 10;
      req.headers = { Accept: "application/vnd.github.raw", "Cache-Control": "no-cache" };
      const data = await req.loadJSON();
      if (data && data.days) {
        fm.writeString(path, JSON.stringify(data));
        return data;
      }
    } catch (e) {}
  }
  if (fm.fileExists(path)) return JSON.parse(fm.readString(path));
  return null;
}

function at(day, hhmm) {
  const [y, m, d] = day.split("-").map(Number);
  const [h, mi] = hhmm.split(":").map(Number);
  return new Date(y, m - 1, d, h, mi);
}

function dayKey(date) {
  const p = (n) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${p(date.getMonth() + 1)}-${p(date.getDate())}`;
}

function dayLabel(day, now) {
  const today = dayKey(now);
  const tmr = new Date(now);
  tmr.setDate(now.getDate() + 1);
  if (day === today) return "Сегодня";
  if (day === dayKey(tmr)) return "Завтра";
  const d = at(day, "12:00");
  const wd = ["Вс", "Пн", "Вт", "Ср", "Чт", "Пт", "Сб"][d.getDay()];
  return `${wd}, ${d.getDate()}.${String(d.getMonth() + 1).padStart(2, "0")}`;
}

function upcoming(data, now) {
  const out = [];
  const today = dayKey(now);
  for (const day of Object.keys(data.days).sort()) {
    if (day < today) continue;
    for (const l of data.days[day].lessons || []) {
      const start = at(day, l.start);
      const end = at(day, l.end);
      if (end > now) out.push({ ...l, day, startD: start, endD: end });
    }
  }
  return out;
}

function hhmm(iso) {
  const d = new Date(iso);
  const p = (n) => String(n).padStart(2, "0");
  return `${p(d.getDate())}.${p(d.getMonth() + 1)} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

// Bot sometimes breaks: say so, but keep showing the last known schedule.
function warning(data, now) {
  const st = data.status || {};
  if (st.ok === false) return `⚠️ ${st.error || "бот не отвечает"} · данные от ${st.last_ok ? hhmm(st.last_ok) : "—"}`;
  const checked = st.checked || data.updated;
  if (checked) {
    const h = Math.floor((now - new Date(checked)) / 3600000);
    // Updates run hourly 06–21, so a night-time gap is normal.
    const day = now.getHours() >= 7 && now.getHours() <= 22;
    if (h >= (day ? 3 : 11)) return `⚠️ не обновлялось ${h} ч`;
  }
  return null;
}

// The bot leaves the room empty for replacements: fall back to the room from the
// regular schedule, marked with "?" since it may differ.
function roomText(l) {
  if (l.room) return `каб. ${l.room}`;
  if (l.room_planned) return `каб. ${l.room_planned}?`;
  return l.replacement ? "каб. ?" : "";
}

const short = (s) => (s || "—").replace(/\s*\(.*\)\s*$/, "");

// Compact names for the narrow right panel. Known long subjects first, then generic rules.
const ABBR = {
  "безпека життєдіяльності та цивільний захист": "БЖД і ЦЗ",
  "безпека життєдіяльності": "БЖД",
};
function compact(s, max = 23) {
  let n = short(s).replace(/\s*(за\s+)?професійн\S*\s+спрямуванн\S*/gi, "");
  const known = ABBR[n.toLowerCase()];
  if (known) return known;
  if (n.length <= max) return n;
  n = n.replace(/Українськ\S*/g, "Укр.").replace(/Іноземн\S*/g, "Іноз.").replace(/Зарубіжн\S*/g, "Заруб.");
  if (n.length > max && n.includes(":")) n = n.split(":")[0];
  if (n.length > max) {
    // Shorten long words after the first one: "економічної" -> "екон."
    n = n.split(" ").map((w, i) => (i && w.length > 7 ? w.slice(0, 4) + "." : w)).join(" ");
  }
  return n;
}

function inText(ms) {
  const m = Math.max(1, Math.round(ms / 60000));
  if (m < 60) return `${m} мин`;
  const h = Math.floor(m / 60), r = m % 60;
  return r ? `${h} ч ${r} мин` : `${h} ч`;
}

// ---------------------------------------------------------------- ui helpers
function txt(stack, s, font, color, lines = 1, scale = 0.6) {
  const t = stack.addText(s);
  t.font = font;
  t.textColor = color;
  t.lineLimit = lines;
  t.minimumScaleFactor = scale;
  return t;
}

function background(w) {
  const g = new LinearGradient();
  g.colors = [COLORS.bgTop, COLORS.bgBottom];
  g.locations = [0, 1];
  g.startPoint = new Point(0, 0);
  g.endPoint = new Point(1, 1);
  w.backgroundGradient = g;
}

function pill(stack, s, color) {
  const p = stack.addStack();
  p.backgroundColor = color || COLORS.pill;
  p.cornerRadius = 6;
  p.setPadding(2, 6, 2, 6);
  txt(p, s, Font.semiboldRoundedSystemFont(10), COLORS.text);
}

function iconBox(stack, subject, size) {
  const box = stack.addStack();
  box.size = new Size(size, size);
  box.cornerRadius = size / 4;
  box.backgroundColor = COLORS.panel;
  box.centerAlignContent();
  box.addSpacer();
  txt(box, icon(subject), Font.systemFont(Math.round(size * 0.55)), COLORS.text);
  box.addSpacer();
}

function mainLesson(col, cur, now, compact) {
  const ongoing = cur.startD <= now;
  const top = col.addStack();
  txt(top, ongoing ? "СЕЙЧАС ИДЁТ" : compact ? "ДАЛЕЕ" : "СЛЕДУЮЩАЯ ПАРА", Font.heavySystemFont(10), COLORS.dim);
  if (cur.replacement || cur.predicted) {
    top.addSpacer(6);
    txt(top, cur.replacement ? "🔄 ЗАМІНА" : "≈ ПРИМЕРНО", Font.heavySystemFont(10), cur.replacement ? COLORS.replace : COLORS.accent);
  }
  col.addSpacer(compact ? 5 : 7);

  const row = col.addStack();
  row.centerAlignContent();
  iconBox(row, cur.subject, compact ? 32 : 40);
  row.addSpacer(8);

  const info = row.addStack();
  info.layoutVertically();
  const name = short(cur.subject);
  const long = name.length > 16;
  txt(info, name, Font.boldRoundedSystemFont(compact ? 13 : 15), COLORS.text, long ? 2 : 1, 0.75);
  info.addSpacer(3);
  const room = roomText(cur);
  if (room) pill(info, room, cur.replacement ? COLORS.replace : COLORS.pill);
  if (!compact && !long && cur.teacher) {
    info.addSpacer(3);
    txt(info, cur.teacher, Font.mediumRoundedSystemFont(11), COLORS.dim);
  }

  col.addSpacer();
  txt(col, `${cur.start} – ${cur.end}`, Font.boldRoundedSystemFont(compact ? 20 : 28), COLORS.text, 1, 0.6);
  let tail;
  if (ongoing) tail = `ещё ${inText(cur.endD - now)}`;
  else if (cur.startD - now < 3 * 3600000) tail = `через ${inText(cur.startD - now)}`;
  else tail = dayLabel(cur.day, now);
  txt(col, `${cur.n} пара · ${tail}`, Font.semiboldRoundedSystemFont(compact ? 11 : 13), COLORS.accent);
}

function nextPanel(stack, cur, rest, after, warn, now) {
  const panel = stack.addStack();
  panel.layoutVertically();
  panel.backgroundColor = COLORS.panel;
  panel.cornerRadius = 14;
  panel.setPadding(9, 10, 9, 10);
  panel.size = new Size(154, 0);

  const head = panel.addStack();
  txt(head, "ДАЛЬШЕ", Font.heavySystemFont(10), COLORS.dim);
  head.addSpacer();
  const last = rest.length ? rest[rest.length - 1] : cur;
  txt(head, `до ${last.end}`, Font.heavySystemFont(10), COLORS.accent);
  panel.addSpacer(5);

  const max = warn ? 2 : 3;
  if (!rest.length) {
    txt(panel, "Больше пар нет 🎉", Font.boldRoundedSystemFont(12), COLORS.text);
    if (after) {
      panel.addSpacer(3);
      txt(panel, `${dayLabel(after.day, now)} с ${after.start}`, Font.mediumRoundedSystemFont(10), COLORS.dim);
      txt(panel, `${icon(after.subject)} ${compact(after.subject)}`, Font.mediumRoundedSystemFont(10), COLORS.dim, 1, 0.7);
    }
  }
  rest.slice(0, max).forEach((l, i) => {
    if (i) panel.addSpacer(5);
    const r = panel.addStack();
    r.centerAlignContent();
    txt(r, `${icon(l.subject)} `, Font.systemFont(11), COLORS.text);
    txt(r, compact(l.subject), Font.boldRoundedSystemFont(12), l.replacement ? COLORS.replace : COLORS.text, 1, 0.7);
    const meta = [`${l.start}–${l.end}`, roomText(l)].filter(Boolean).join(" · ");
    txt(panel, meta, Font.mediumRoundedSystemFont(10), COLORS.dim);
  });
  if (rest.length > max) {
    panel.addSpacer(3);
    txt(panel, `+ ещё ${rest.length - max}`, Font.mediumRoundedSystemFont(10), COLORS.dim);
  }
  panel.addSpacer();
  if (warn) {
    txt(panel, warn, Font.mediumRoundedSystemFont(8), COLORS.accent, 2);
  } else if (rest.length && rest.length <= 2 && after) {
    // Fill the free space with a peek at the next school day.
    // Two short lines instead of one long cut-off line.
    txt(panel, `${dayLabel(after.day, now)} с ${after.start}`, Font.mediumRoundedSystemFont(9), COLORS.dim);
    txt(panel, `${icon(after.subject)} ${compact(after.subject)}`, Font.semiboldRoundedSystemFont(10), COLORS.dim, 1, 0.7);
  }
}

function dayList(w, day, lessons, now, maxRows) {
  txt(w, `📅 ${dayLabel(day, now).toUpperCase()}`, Font.heavySystemFont(10), COLORS.dim);
  w.addSpacer(6);
  for (const l of lessons.slice(0, maxRows)) {
    const past = at(day, l.end) <= now;
    const color = past ? COLORS.dim : COLORS.text;
    const r = w.addStack();
    r.centerAlignContent();
    r.spacing = 8;
    const t = r.addStack();
    t.size = new Size(82, 0);
    txt(t, `${l.start}–${l.end}`, Font.semiboldRoundedSystemFont(12), past ? COLORS.dim : COLORS.accent);
    const c = r.addStack();
    c.layoutVertically();
    txt(c, `${icon(l.subject)} ${l.subject}`, Font.boldRoundedSystemFont(12), l.replacement && !past ? COLORS.replace : color, 1, 0.7);
    const meta = [roomText(l), l.teacher, l.instead ? `замість: ${short(l.instead)}` : ""].filter(Boolean).join(" · ");
    if (meta) txt(c, meta, Font.mediumRoundedSystemFont(10), COLORS.dim, 1, 0.7);
    w.addSpacer(6);
  }
}

// ---------------------------------------------------------------- widget
async function build() {
  const w = new ListWidget();
  background(w);
  const family = config.widgetFamily || "medium";
  w.setPadding(14, 16, 14, 14);
  w.url = "tg://resolve?domain=DACTE_SCS_Bot";
  const now = new Date();
  const data = await loadData();

  if (!data) {
    txt(w, "Нет данных", Font.boldRoundedSystemFont(16), COLORS.text);
    txt(w, "Нет интернета и сохранённого расписания", Font.systemFont(11), COLORS.dim, 2);
    w.refreshAfterDate = new Date(Date.now() + 15 * 60000);
    return w;
  }

  const warn = warning(data, now);
  const list = upcoming(data, now).map((l) => ({ ...l, predicted: !!(data.days[l.day] || {}).predicted }));
  const cur = list[0];
  if (!cur) {
    txt(w, "ПАР НЕТ", Font.heavySystemFont(10), COLORS.dim);
    w.addSpacer();
    txt(w, "Отдыхай 😌", Font.boldRoundedSystemFont(24), COLORS.text);
    w.addSpacer(2);
    // The bot only knows today and tomorrow, so on weekends Monday shows up on Sunday morning.
    const tmr = new Date(now);
    tmr.setDate(now.getDate() + 1);
    const tKey = dayKey(tmr);
    let hint = "Новые пары появятся, когда бот их выдаст";
    if (data.days[tKey] && !(data.days[tKey].lessons || []).length) hint = "Завтра пар нет 🎉";
    else if (now.getDay() === 6 || (now.getDay() === 0 && now.getHours() < 6))
      hint = "Пары на понедельник появятся в воскресенье утром";
    txt(w, warn || hint, Font.mediumRoundedSystemFont(11), warn ? COLORS.accent : COLORS.dim, 2);
    w.refreshAfterDate = new Date(Date.now() + 60 * 60000);
    return w;
  }
  const rest = list.slice(1).filter((l) => l.day === cur.day);
  const after = list.find((l) => l.day !== cur.day);

  if (family === "small") {
    mainLesson(w, cur, now, true);
    if (warn) txt(w, warn, Font.mediumRoundedSystemFont(8), COLORS.accent, 2);
  } else {
    const row = w.addStack();
    const left = row.addStack();
    left.layoutVertically();
    mainLesson(left, cur, now, false);
    row.addSpacer(10);
    nextPanel(row, cur, rest, after, warn, now);
    if (family === "large") {
      w.addSpacer(12);
      const today = (data.days[cur.day] || {}).lessons || [];
      dayList(w, cur.day, today, now, 5);
      if (after && today.length <= 3) {
        w.addSpacer(4);
        dayList(w, after.day, (data.days[after.day] || {}).lessons || [], now, 5 - today.length + 1);
      }
      w.addSpacer();
    }
  }

  // Refresh at the next change point (start or end of the current pair), at most in 30 min.
  const nextChange = cur.startD > now ? cur.startD : cur.endD;
  w.refreshAfterDate = new Date(Math.min(nextChange.getTime() + 30000, Date.now() + 30 * 60000));
  return w;
}

const widget = await build();
if (config.runsInWidget) {
  Script.setWidget(widget);
} else {
  await widget.presentMedium();
}
Script.complete();
