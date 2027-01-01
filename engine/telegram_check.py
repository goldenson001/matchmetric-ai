"""Read-only bot and optional destination diagnostics; never print secrets or IDs."""
import json
import os
import re
import urllib.request
from .notifications import NoRedirect

def request(token,method,payload):
    # Only the two read-only API methods are supported.
    if method not in ("getMe","getChatMember"):raise ValueError("unsupported operation")
    req=urllib.request.Request("https://api.telegram.org/bot"+token+"/"+method,
        data=json.dumps(payload).encode(),headers={"Content-Type":"application/json"},method="POST")
    try:
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=15) as res:
            obj=json.loads(res.read(100_001))
            return obj.get("result") if obj.get("ok") is True else None
    except Exception:return None

def check(token,chat,reader=request):
    if not token:return "token missing"
    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+",token):return "token format invalid"
    bot=reader(token,"getMe",{})
    if not isinstance(bot,dict) or bot.get("is_bot") is not True or type(bot.get("id")) is not int:return "bot validation failed"
    if not chat:return "bot verified; destination not configured"
    if not re.fullmatch(r"(?:@[A-Za-z0-9_]{5,}|-?[0-9]+)",chat):return "bot verified; destination format invalid"
    member=reader(token,"getChatMember",{"chat_id":chat,"user_id":bot["id"]})
    if not isinstance(member,dict):return "bot verified; destination inaccessible"
    if member.get("status")=="creator" or (member.get("status")=="administrator" and member.get("can_post_messages") is True):
        return "bot verified; posting permission confirmed (no message sent)"
    return "bot verified; channel posting permission not confirmed"

if __name__=="__main__":
    print("Telegram configuration:",check(os.getenv("TELEGRAM_BOT_TOKEN",""),os.getenv("TELEGRAM_CHAT_ID","")))
