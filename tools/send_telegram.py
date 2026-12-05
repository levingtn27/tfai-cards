#!/usr/bin/env python3
"""Send due Telegram posts from telegram/queue/*.json.

Queue file = JSON list of items:
  {"id": "2026-12-05-3d-print-farm", "send_at": "2026-12-05T13:30:00+04:00",
   "photo": "https://raw.githubusercontent.com/.../card.png", "text": "caption text"}
Sent ids are appended to telegram/sent.txt (so nothing is sent twice).
Env: TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID (e.g. @talentsforai). DRY_RUN=1 prints only.
Items more than STALE_HOURS late are skipped (marked "skipped") so an outage never dumps old posts.
"""
import json, os, sys, glob, urllib.request, urllib.parse
from datetime import datetime, timezone, timedelta

STALE_HOURS = 6
token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
chat = os.environ.get("TELEGRAM_CHAT_ID", "")
dry = os.environ.get("DRY_RUN") == "1"

def api(method, params):
    data = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/{method}", data=data)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)

sent_file = "telegram/sent.txt"
sent = set()
if os.path.exists(sent_file):
    sent = {l.split()[0] for l in open(sent_file) if l.strip()}
now = datetime.now(timezone.utc)
log = []
for path in sorted(glob.glob("telegram/queue/*.json")):
    for it in json.load(open(path)):
        iid = it["id"]
        if iid in sent:
            continue
        due = datetime.fromisoformat(it["send_at"])
        if due > now:
            continue
        if now - due > timedelta(hours=STALE_HOURS):
            log.append(f"{iid} skipped (stale)")
            continue
        text = it["text"]
        photo = it.get("photo")
        print(f"sending {iid} (due {it['send_at']})")
        if not dry and (not token or not chat):
            sys.exit("TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID missing (set repo secrets)")
        if dry:
            log.append(f"{iid} dry-run")
            continue
        try:
            if photo and len(text) <= 1024:
                res = api("sendPhoto", {"chat_id": chat, "photo": photo, "caption": text})
            elif photo:  # caption too long: photo first, text as second message
                api("sendPhoto", {"chat_id": chat, "photo": photo})
                res = api("sendMessage", {"chat_id": chat, "text": text, "disable_web_page_preview": "true"})
            else:
                res = api("sendMessage", {"chat_id": chat, "text": text})
            log.append(f"{iid} sent msg={res['result']['message_id']}")
        except Exception as e:
            print(f"ERROR {iid}: {e}", file=sys.stderr)
            log.append(f"{iid} error")
if not dry:
    with open(sent_file, "a") as f:
        for l in log:
            if l.endswith("error") or l.endswith("dry-run"):
                continue
            f.write(l + "\n")
print("\n".join(log) or "nothing due")
