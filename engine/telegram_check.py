"""Read-only bot and optional destination diagnostics; never print secrets or IDs."""
import json
import os
import re
import urllib.request
import argparse
from .notifications import NoRedirect, send

def request(token,method,payload):
    # Only read-only diagnostics are supported.
    if method not in ("getMe","getChatMember","getChat"):raise ValueError("unsupported operation")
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
    if chat.lower()=="@"+str(bot.get("username","")).lower() or chat==str(bot["id"]):
        return "bot verified; destination is the bot itself"
    if re.fullmatch(r"[1-9][0-9]*",chat):
        dest=reader(token,"getChat",{"chat_id":chat})
        if isinstance(dest,dict) and dest.get("type")=="private" and str(dest.get("id"))==chat:
            return "bot verified; private chat accessible (no message sent)"
        return "bot verified; private chat inaccessible (tap Start first)"
    member=reader(token,"getChatMember",{"chat_id":chat,"user_id":bot["id"]})
    if not isinstance(member,dict):return "bot verified; destination inaccessible"
    if member.get("status")=="creator" or (member.get("status")=="administrator" and member.get("can_post_messages") is True):
        return "bot verified; posting permission confirmed (no message sent)"
    return "bot verified; channel posting permission not confirmed"

def delivery_test(token,chat,reader=request,sender=send):
    result=check(token,chat,reader)
    if "private chat accessible" not in result and "posting permission confirmed" not in result:
        return result
    if not sender(token,chat,"MatchMetric AI · Connection test\nYour Telegram destination is connected. This is a setup test, not a prediction."):
        return "delivery failed"
    return "test message delivered"

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--test-delivery",action="store_true")
    args=parser.parse_args()
    token=os.getenv("TELEGRAM_BOT_TOKEN","");chat=os.getenv("TELEGRAM_CHAT_ID","")
    result=delivery_test(token,chat) if args.test_delivery else check(token,chat)
    print("Telegram configuration:",result)
    if args.test_delivery and result!="test message delivered":raise SystemExit(1)
