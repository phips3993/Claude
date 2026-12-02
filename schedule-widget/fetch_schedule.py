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
    "group": re.compile(r"Груп[аи][ \t]*:[ \t]*(.*)", re.I),
    "subject": re.compile(r"(?:Предмет|Дисципліна)[ \t]*:[ \t]*(.*)", re.I),
    "teacher": re.compile(r"Викладач[ \t]*:[ \t]*(.*)", re.I),
    "room": re.compile(r"(?:Кабінет|Аудиторія)[ \t]*:[ \t]*(.*)", re.I),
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
        old = by_n.get(l["n"])
        if l["replacement"] and old and not old["replacement"]:
            l = dict(l, instead=old["subject"], room_planned=old["room"])  # keep what was replaced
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
    # Where the code went (app / SMS / e-mail...), without any secret values.
    where = type(sent.type).__name__.replace("SentCodeType", "")
    nxt = type(sent.next_type).__name__.replace("CodeType", "") if sent.next_type else "-"
    (DATA_DIR / "login_hint.txt").write_text(f"code sent via: {where}; next option: {nxt}\n")
    print(f"Code sent via {where} (next option: {nxt}). Now run the workflow with action=login-finish.")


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


async def collect(c, after_id, quiet=3.0, limit=25.0):
    """Wait until the bot stops sending (quiet seconds) or limit runs out; return its messages."""
    seen, last_change, waited = {}, 0.0, 0.0
    while waited < limit:
        await asyncio.sleep(1.0)
        waited += 1.0
        msgs = [m async for m in c.iter_messages(BOT, min_id=after_id) if not m.out]
        state = {m.id: (m.raw_text, m.edit_date) for m in msgs}
        if state != seen:
            seen, last_change = state, waited
            current = msgs
        elif seen and waited - last_change >= quiet:
            break
    return sorted(current, key=lambda m: m.id) if seen else []


async def ask(c, text):
    """Send a button text to the bot, click an inline choice if offered, return bot replies."""
    sent = await c.send_message(BOT, text)
    replies = await collect(c, sent.id)
    from telethon.tl.types import ReplyInlineMarkup

    for m in replies:
        # Only inline buttons are choices; the reply keyboard is the bot's main menu.
        if not m.buttons or not isinstance(m.reply_markup, ReplyInlineMarkup):
            continue
        flat = [b for row in m.buttons for b in row]
        hit = None
        for pat in CHOICE_PATTERNS:
            hit = next((b for b in flat if re.search(pat, b.text or "", re.I)), None)
            if hit:
                break
        if hit:
            try:
                await hit.click()
            except Exception as e:
                print("button click failed:", e)
            replies = await collect(c, sent.id)
        break
    return sent.id, replies


def describe(m):
    buttons = [[b.text for b in row] for row in (m.buttons or [])]
    return {"text": m.raw_text, "buttons": buttons}


def predict(days, day_iso):
    """Bot down and no data for this day: copy the same weekday 14 days back (same
    чисельник/знаменник week), else 7 days back. Marked as predicted."""
    d = dt.date.fromisoformat(day_iso)
    for back in (14, 7):
        src = days.get((d - dt.timedelta(days=back)).isoformat())
        if src and src.get("lessons") and not src.get("predicted"):
            return {"label": src.get("label", ""), "lessons": [dict(l, replacement=False) for l in src["lessons"]],
                    "empty": False, "predicted": True, "from": (d - dt.timedelta(days=back)).isoformat()}
    return None


async def ask_bot():
    """Return (texts, raw, error). error is None when the bot answered."""
    sess = load_enc(SESSION_FILE)["session"]
    c = client(sess)
    await c.connect()
    if not await c.is_user_authorized():
        sys.exit("Session is no longer valid: run login-start / login-finish again.")
    texts, raw, to_delete, error = [], [], [], None
    try:
        for button in DAY_BUTTONS:
            sent_id, replies = await ask(c, button)
            to_delete += [sent_id] + [m.id for m in replies]
            raw += [dict(describe(m), asked=button) for m in replies]
            texts += [m.raw_text for m in replies if m.raw_text]
            if not replies:
                error = "бот не отвечает"
                break
    except Exception as e:
        error = f"ошибка Telegram: {type(e).__name__}"
        print("telegram error:", repr(e))
    finally:
        try:
            await c.delete_messages(BOT, to_delete, revoke=True)  # keep the chat clean
        except Exception as e:
            print("cleanup failed:", e)
        await c.disconnect()
    return texts, raw, error


async def fetch():
    if not SESSION_FILE.exists():
        print("Not logged in yet: run the workflow with action=login-start, then login-finish.")
        return
    data = {"days": {}}
    if SCHEDULE_FILE.exists():
        data = json.loads(SCHEDULE_FILE.read_text())
    days = data.setdefault("days", {})
    now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes")

    texts, raw, error = await ask_bot()
    (DATA_DIR / "last_raw.json").write_text(json.dumps({"at": now, "replies": raw}, ensure_ascii=False, indent=1))
    parsed = parse_messages(texts) if not error else {}
    if not error and not parsed:
        error = "бот ответил без расписания"

    for k, v in parsed.items():
        # Never wipe a known day with an empty answer unless the bot explicitly said "no lessons".
        if v["lessons"] or v["empty"] or k not in days:
            days[k] = v
        print(k, v["label"], [f'{l["n"]}:{l["subject"]}' + (" (заміна)" if l["replacement"] else "") for l in v["lessons"]])

    if error:
        print("BOT PROBLEM:", error)
        print("--- raw bot replies ---")
        print("\n=====\n".join(texts) or "(none)")
        kyiv_today = (dt.datetime.utcnow() + dt.timedelta(hours=2)).date()
        for off in (0, 1):
            k = (kyiv_today + dt.timedelta(days=off)).isoformat()
            if k not in days and (guess := predict(days, k)):
                days[k] = guess

    status = data.get("status", {})
    status.update({"checked": now, "ok": error is None, "error": error})
    if error is None:
        status["last_ok"] = now
    data["status"] = status
    cutoff = (dt.date.today() - dt.timedelta(days=KEEP_DAYS)).isoformat()
    data["days"] = {k: v for k, v in sorted(days.items()) if k >= cutoff}
    data["updated"] = status.get("last_ok", now)
    SCHEDULE_FILE.parent.mkdir(parents=True, exist_ok=True)
    SCHEDULE_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=1))
    # A bot outage is expected sometimes: don't fail the run (no error e-mails), the widget shows it.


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
