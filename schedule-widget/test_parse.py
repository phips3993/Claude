"""Parser check against the bot's message format (from a screenshot)."""
from fetch_schedule import parse_messages

SAMPLE = """📅 07.12.2026 (Понеділок, Чисельник)
📋 РОЗКЛАД ЗАНЯТЬ 📋
2️⃣ Пара (9:30:00 - 10:50:00)
👥 Група: К9-25-1
📖 Предмет: Українська мова
👤 Викладач: Михайлець Я.В.
🚪 Кабінет: 414

📋 РОЗКЛАД ЗАНЯТЬ 📋
3️⃣ Пара (11:10:00 - 12:30:00)
👥 Група: К9-25-1
📖 Предмет: Математика
👤 Викладач: Євдокимов І.В.
🚪 Кабінет: 404

📋 РОЗКЛАД ЗАНЯТЬ 📋
4️⃣ Пара (12:40:00 - 14:00:00)
👥 Група: К9-25-1
📖 Предмет: Фізична культура
👤 Викладач: Мотайов М.М.
🚪 Кабінет: С/3"""

REPLACEMENT = """📅 07.12.2026 (Понеділок, Чисельник)
🔄 ЗАМІНА 🔄
3️⃣ Пара (11:10:00 - 12:30:00)
👥 Група: К9-25-1
📖 Предмет: Історія України
👤 Викладач: Петренко О.О.
🚪 Кабінет: 210"""

days = parse_messages([SAMPLE])
d = days["2026-12-07"]
assert d["label"] == "Понеділок, Чисельник"
assert [l["n"] for l in d["lessons"]] == [2, 3, 4]
assert d["lessons"][0] == {
    "n": 2, "start": "09:30", "end": "10:50", "replacement": False,
    "group": "К9-25-1", "subject": "Українська мова", "teacher": "Михайлець Я.В.", "room": "414",
}
assert d["lessons"][2]["room"] == "С/3"

days = parse_messages([SAMPLE, REPLACEMENT])
l3 = days["2026-12-07"]["lessons"][1]
assert l3["replacement"] and l3["subject"] == "Історія України", l3
assert len(days["2026-12-07"]["lessons"]) == 3
print("ok")

# --- outage handling: keep old data, predict missing days, report status
import asyncio, json, os, tempfile, datetime as dt
from pathlib import Path
import fetch_schedule as fs

tmp = Path(tempfile.mkdtemp())
fs.DATA_DIR, fs.SCHEDULE_FILE, fs.SESSION_FILE = tmp, tmp / "schedule.json", tmp / "session.enc"
fs.SESSION_FILE.write_text("x")

async def good():
    return [SAMPLE], [], None
fs.ask_bot = good
asyncio.run(fs.fetch())
d = json.loads(fs.SCHEDULE_FILE.read_text())
assert d["status"]["ok"] and len(d["days"]["2026-12-07"]["lessons"]) == 3

async def down():
    return [], [], "бот не отвечает"
fs.ask_bot = down
asyncio.run(fs.fetch())
d = json.loads(fs.SCHEDULE_FILE.read_text())
assert not d["status"]["ok"] and d["status"]["error"] == "бот не отвечает"
assert len(d["days"]["2026-12-07"]["lessons"]) == 3, "old data must survive an outage"

# prediction: same weekday 7 days later is filled from 2026-12-07
guess = fs.predict(d["days"], "2026-12-14")
assert guess["predicted"] and guess["from"] == "2026-12-07" and len(guess["lessons"]) == 3
print("outage ok")

# real replacement format from the bot (2026-12-02)
REAL = "📅 02.12.2026 (Середа, Знаменник)\n📋 РОЗКЛАД ЗАНЯТЬ 📋\n1⃣ Пара (8:00:00 - 9:20:00)\n👥 Група: K9-25-1\n📖 Предмет: Інформатика\n👤 Викладач: Турчак А.Б.\n🚪 Кабінет: 408\n\n🔄 ЗАМІНИ ЗАНЯТЬ 🔄\n1⃣ Пара (8:00:00 - 9:20:00)\n👥 Група: K9-25-1\n📖 Предмет: Українська мова\n👤 Викладач: Коваленко В.І.\n🚪 Кабінет:"
l = parse_messages([REAL])["2026-12-02"]["lessons"]
assert len(l) == 1 and l[0]["replacement"] and l[0]["instead"] == "Інформатика" and l[0]["room"] == "", l
print("real ok")
