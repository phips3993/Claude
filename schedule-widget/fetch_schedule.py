"""Pull the class schedule from the college Telegram bot and save it as JSON.

Runs on GitHub Actions under the user's own Telegram account (a bot cannot
read another bot), so the Telethon session is stored encrypted.

Modes:
  login-start            send the login code to the Telegram app
  login-finish <code>    finish login with that code (and TG_2FA if set)
  fetch                  ask the bot for today/tomorrow and update schedule.json

Env (GitHub secrets): TG_API_ID, TG_API_HASH, TG_PHONE, SESSION_KEY, TG_2FA (optional)
"""
import asyncio
import base64
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

BOT = os.environ.get("TG_BOT", "DACTE_SCS_Bot")
DATA_DIR = Path(os.environ.get("DATA_DIR", "data"))
SESSION_FILE = DATA_DIR / "session.enc"
PENDING_FILE = DATA_DIR / "pending.enc"
SCHEDULE_FILE = DATA_DIR / "schedule.json"
KEEP_DAYS = 21

# Texts of the bot's reply-keyboard buttons (a button press just sends its text).
DAY_BUTTONS = ["📘 Сьогодні", "📕 Завтра"]
# If the bot then offers inline buttons, prefer "all together", then lessons.
CHOICE_PATTERNS = [r"раз[оі]м|все|усі|всі", r"урок|пар|занят"]


# ---------------------------------------------------------------- crypto
def _fernet():
    from cryptography.fernet import Fernet
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

    secret = os.environ["SESSION_KEY"].encode()
    kdf = PBKDF2HMAC(hashes.SHA256(), 32, b"schedule-widget-v1", 390_000)
    return Fernet(base64.urlsafe_b64encode(kdf.derive(secret)))


def save_enc(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(_fernet().encrypt(json.dumps(obj).encode()))


def load_enc(path: Path):
    return json.loads(_fernet().decrypt(path.read_bytes()))


# ---------------------------------------------------------------- parsing
HEADER_RE = re.compile(r"(\d{2})\.(\d{2})\.(\d{4})\s*\(([^)]*)\)")
PAIR_RE = re.compile(r"(\d+)\D{0,6}Пара\s*\((\d{1,2}:\d{2})(?::\d{2})?\s*[-–]\s*(\d{1,2}:\d{2})(?::\d{2})?\)", re.I)
FIELD_RE = {
    "group": re.compile(r"Груп[аи]\s*:\s*(.+)", re.I),
    "subject": re.compile(r"(?:Предмет|Дисципліна)\s*:\s*(.+)", re.I),
    "teacher": re.compile(r"Викладач\s*:\s*(.+)", re.I),
    "room": re.compile(r"(?:Кабінет|Аудиторія)\s*:\s*(.+)", re.I),
}
REPLACE_RE = re.compile(r"ЗАМІН|ЗАМЕН", re.I)
NONE_RE = re.compile(r"(немає|відсутн|нема)\S*\s+(пар|занять|замін)", re.I)


def parse_messages(texts):
    """Return {date_iso: {"label": str, "lessons": [...], "empty": bool}}."""
    days = {}
    current = None
    for text in texts:
        m = HEADER_RE.search(text)
        if m:
            d, mo, y, label = m.groups()
            current = f"{y}-{mo}-{d}"
            days.setdefault(current, {"label": label.strip(), "lessons": [], "empty": False})
        if current is None:
            continue
        # Each lesson is a paragraph: "📋 РОЗКЛАД ЗАНЯТЬ 📋" (or a ЗАМІНА header),
        # "2️⃣ Пара (9:30:00 - 10:50:00)", Група, Предмет, Викладач, Кабінет.
        for block in re.split(r"\n\s*\n", text.replace("🔟", "10")):
            p = PAIR_RE.search(block)
            if not p:
                continue
            lesson = {
                "n": int(p.group(1)),
                "start": p.group(2).zfill(5),
                "end": p.group(3).zfill(5),
                "replacement": bool(REPLACE_RE.search(block)),
            }
            for key, rx in FIELD_RE.items():
                f = rx.search(block)
                lesson[key] = f.group(1).strip() if f else ""
            days[current]["lessons"].append(lesson)
        if NONE_RE.search(text) and not days[current]["lessons"]:
            days[current]["empty"] = True
    for day in days.values():
        day["lessons"] = merge_replacements(day["lessons"])
    return days


def merge_replacements(lessons):
    """A replacement for pair N overrides the regular lesson for pair N."""
    by_n = {}
    for l in sorted(lessons, key=lambda x: (x["n"], x["replacement"])):
        by_n[l["n"]] = l  # replacement sorts last, so it wins
    return [by_n[n] for n in sorted(by_n)]


# ---------------------------------------------------------------- telegram
def client(session_str=""):
    from telethon import TelegramClient
    from telethon.sessions import StringSession

    return TelegramClient(
        StringSession(session_str), int(os.environ["TG_API_ID"]), os.environ["TG_API_HASH"],
        device_model="Schedule widget", app_version="1.0",
    )


async def login_start():
    c = client()
    await c.connect()
    sent = await c.send_code_request(os.environ["TG_PHONE"])
    save_enc(PENDING_FILE, {"session": c.session.save(), "hash": sent.phone_code_hash})
    await c.disconnect()
    print("Code sent to your Telegram app. Now run the workflow with action=login-finish.")


async def login_finish(code: str):
    from telethon.errors import SessionPasswordNeededError

    pending = load_enc(PENDING_FILE)
    c = client(pending["session"])
    await c.connect()
    try:
        await c.sign_in(os.environ["TG_PHONE"], code.strip(), phone_code_hash=pending["hash"])
    except SessionPasswordNeededError:
        pw = os.environ.get("TG_2FA")
        if not pw:
            sys.exit("This account has a cloud password: add it as the TG_2FA secret and log in again.")
        await c.sign_in(password=pw)
    me = await c.get_me()
    save_enc(SESSION_FILE, {"session": c.session.save()})
    PENDING_FILE.unlink(missing_ok=True)
    await c.disconnect()
    print(f"Logged in as user id {me.id}. Session saved (encrypted).")


async def ask(c, text, wait=4.0):
    """Send a button text to the bot, click an inline choice if offered, return bot replies."""
    sent = await c.send_message(BOT, text)
    my_ids = [sent.id]
    await asyncio.sleep(wait)
    replies = [m async for m in c.iter_messages(BOT, min_id=sent.id) if not m.out]
    for m in replies:
        if not m.buttons:
            continue
        flat = [b for row in m.buttons for b in row]
        for pat in CHOICE_PATTERNS:
            hit = next((b for b in flat if re.search(pat, b.text or "", re.I)), None)
            if hit:
                await hit.click()
                await asyncio.sleep(wait)
                replies = [r async for r in c.iter_messages(BOT, min_id=sent.id) if not r.out]
                break
        break
    replies.sort(key=lambda m: m.id)
    return my_ids, replies


async def fetch():
    sess = load_enc(SESSION_FILE)["session"]
    c = client(sess)
    await c.connect()
    if not await c.is_user_authorized():
        sys.exit("Session is no longer valid: run login-start / login-finish again.")

    texts, to_delete = [], []
    for button in DAY_BUTTONS:
        mine, replies = await ask(c, button)
        to_delete += mine + [m.id for m in replies]
        texts += [m.raw_text for m in replies if m.raw_text]
    # Keep the chat with the bot clean.
    try:
        await c.delete_messages(BOT, to_delete, revoke=True)
    except Exception as e:  # not fatal
        print("cleanup failed:", e)
    await c.disconnect()

    parsed = parse_messages(texts)
    if not parsed:
        print("--- raw bot replies ---")
        print("\n=====\n".join(texts))
        sys.exit("Could not find any dates in the bot's replies (format changed?).")

    data = {"days": {}}
    if SCHEDULE_FILE.exists():
        data = json.loads(SCHEDULE_FILE.read_text())
    data["days"].update(parsed)
    cutoff = (dt.date.today() - dt.timedelta(days=KEEP_DAYS)).isoformat()
    data["days"] = {k: v for k, v in sorted(data["days"].items()) if k >= cutoff}
    data["updated"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes")
    SCHEDULE_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=1))
    for k, v in parsed.items():
        print(k, v["label"], [f'{l["n"]}:{l["subject"]}' + (" (заміна)" if l["replacement"] else "") for l in v["lessons"]])


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "fetch"
    if mode == "login-start":
        asyncio.run(login_start())
    elif mode == "login-finish":
        asyncio.run(login_finish(sys.argv[2] if len(sys.argv) > 2 else ""))
    elif mode == "fetch":
        asyncio.run(fetch())
    else:
        sys.exit(f"unknown mode {mode}")
