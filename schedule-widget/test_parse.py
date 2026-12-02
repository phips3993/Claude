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
