// Виджет «Следующая пара» для Scriptable.
// Расписание берётся из schedule.json, который GitHub Actions собирает из бота @DACTE_SCS_Bot.

const DATA_URL = "https://raw.githubusercontent.com/phips3993/Claude/schedule-data/schedule.json";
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
  try {
    const req = new Request(DATA_URL + "?t=" + Date.now());
    req.timeoutInterval = 10;
    const data = await req.loadJSON();
    if (data && data.days) {
      fm.writeString(path, JSON.stringify(data));
      return data;
    }
  } catch (e) {}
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
    if (h >= 3) return `⚠️ не обновлялось ${h} ч`;
  }
  return null;
}

const roomText = (r) => (r ? (/^[\dА-ЯA-Z]/i.test(r) ? `каб. ${r}` : r) : "");

// ---------------------------------------------------------------- ui helpers
function txt(stack, s, font, color, lines = 1) {
  const t = stack.addText(s);
  t.font = font;
  t.textColor = color;
  t.lineLimit = lines;
  t.minimumScaleFactor = 0.6;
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
  p.setPadding(2, 7, 2, 7);
  txt(p, s, Font.semiboldRoundedSystemFont(10), COLORS.text);
}

function mainLesson(col, cur, now, compact) {
  const ongoing = cur.startD <= now;
  txt(col, ongoing ? "СЕЙЧАС ИДЁТ" : "СЛЕДУЮЩАЯ ПАРА", Font.heavySystemFont(10), COLORS.dim);
  col.addSpacer(6);

  const row = col.addStack();
  row.centerAlignContent();
  const box = row.addStack();
  box.size = new Size(compact ? 34 : 40, compact ? 34 : 40);
  box.cornerRadius = 10;
  box.backgroundColor = COLORS.panel;
  box.centerAlignContent();
  box.addSpacer();
  txt(box, icon(cur.subject), Font.systemFont(compact ? 18 : 22), COLORS.text);
  box.addSpacer();
  row.addSpacer(8);

  const info = row.addStack();
  info.layoutVertically();
  txt(info, cur.subject || "—", Font.boldRoundedSystemFont(compact ? 13 : 15), COLORS.text, 2);
  info.addSpacer(3);
  const pills = info.addStack();
  if (cur.room) pill(pills, roomText(cur.room));
  if (cur.replacement) {
    pills.addSpacer(4);
    pill(pills, "заміна", COLORS.replace);
  }
  if (cur.predicted) {
    pills.addSpacer(4);
    pill(pills, "≈ примерно", COLORS.pill);
  }

  col.addSpacer();
  txt(col, `${cur.start} – ${cur.end}`, Font.boldRoundedSystemFont(compact ? 22 : 28), COLORS.text);
  const tail = ongoing
    ? `ещё ${Math.max(1, Math.round((cur.endD - now) / 60000))} мин`
    : dayLabel(cur.day, now);
  txt(col, `${cur.n} пара · ${tail}`, Font.semiboldRoundedSystemFont(compact ? 11 : 13), COLORS.accent);
}

function nextPanel(stack, rest, warn) {
  const panel = stack.addStack();
  panel.layoutVertically();
  panel.backgroundColor = COLORS.panel;
  panel.cornerRadius = 14;
  panel.setPadding(10, 10, 10, 10);
  panel.size = new Size(150, 0);

  txt(panel, "ДАЛЬШЕ", Font.heavySystemFont(10), COLORS.dim);
  panel.addSpacer(5);
  if (!rest.length) {
    txt(panel, "Больше пар нет 🎉", Font.semiboldRoundedSystemFont(12), COLORS.text);
  }
  rest.slice(0, 3).forEach((l, i) => {
    if (i) panel.addSpacer(5);
    const r = panel.addStack();
    r.centerAlignContent();
    txt(r, `${icon(l.subject)} `, Font.systemFont(11), COLORS.text);
    txt(r, l.subject, Font.boldRoundedSystemFont(12), l.replacement ? COLORS.replace : COLORS.text);
    const meta = [l.start, roomText(l.room)].filter(Boolean).join(" · ");
    txt(panel, meta + (l.replacement ? " · заміна" : ""), Font.mediumRoundedSystemFont(10), COLORS.dim);
  });
  panel.addSpacer();
  if (warn) txt(panel, warn, Font.mediumRoundedSystemFont(8), COLORS.accent, 2);
}

// ---------------------------------------------------------------- widget
async function build() {
  const w = new ListWidget();
  background(w);
  const family = config.widgetFamily || "medium";
  w.setPadding(14, 16, 14, 14);
  const now = new Date();
  const data = await loadData();

  if (!data) {
    txt(w, "Нет данных", Font.boldRoundedSystemFont(16), COLORS.text);
    txt(w, "Проверь интернет или GitHub Actions", Font.systemFont(11), COLORS.dim, 2);
    return w;
  }

  const warn = warning(data, now);
  const list = upcoming(data, now).map((l) => ({ ...l, predicted: !!(data.days[l.day] || {}).predicted }));
  const cur = list[0];
  if (!cur) {
    txt(w, "ПАР НЕТ", Font.heavySystemFont(10), COLORS.dim);
    w.addSpacer();
    txt(w, "Отдыхай 😌", Font.boldRoundedSystemFont(22), COLORS.text);
    txt(w, warn || "Расписание появится, когда бот его выдаст", Font.systemFont(11), warn ? COLORS.accent : COLORS.dim, 2);
    w.refreshAfterDate = new Date(Date.now() + 60 * 60 * 1000);
    return w;
  }
  const rest = list.slice(1).filter((l) => l.day === cur.day);

  if (family === "small") {
    mainLesson(w, cur, now, true);
    if (warn) txt(w, warn, Font.mediumRoundedSystemFont(8), COLORS.accent, 2);
  } else {
    const row = w.addStack();
    const left = row.addStack();
    left.layoutVertically();
    mainLesson(left, cur, now, false);
    row.addSpacer();
    nextPanel(row, rest, warn);
    if (family === "large") {
      w.addSpacer(10);
      if (cur.instead) txt(w, `🔄 замість: ${cur.instead}`, Font.mediumRoundedSystemFont(12), COLORS.replace);
      if (cur.teacher) txt(w, `👤 ${cur.teacher}`, Font.mediumRoundedSystemFont(12), COLORS.dim);
      const label = data.days[cur.day] && data.days[cur.day].label;
      if (label) txt(w, `📅 ${label}`, Font.mediumRoundedSystemFont(12), COLORS.dim);
      w.addSpacer();
    }
  }

  // Refresh at the next change point (start or end of the current pair), at most in 30 min.
  const nextChange = cur.startD > now ? cur.startD : cur.endD;
  w.refreshAfterDate = new Date(Math.min(nextChange.getTime() + 60000, Date.now() + 30 * 60000));
  return w;
}

const widget = await build();
if (config.runsInWidget) {
  Script.setWidget(widget);
} else {
  await widget.presentMedium();
}
Script.complete();
