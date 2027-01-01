"""Public forecast update feed and opt-in Telegram delivery.

No live wagering, odds triggers, credentials, or subscriber information in
the published feed. Telegram sends at most one neutral digest per successful
deployment and only after the owner enables the integration.
"""
import datetime as dt
import hashlib
import json
import os
import re
import urllib.request
from pathlib import Path
from .identity import moment
from .archive import day_of

SCHEMA=1
MAX_EVENTS=180
MAX_DAYS=7
WEB="https://goldenson001.github.io/matchmetric-ai/#alerts"
TERMINAL={"won","lost","void"}

def event_id(*parts):
    return hashlib.sha256(json.dumps(parts,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()[:24]

def build(previous,report,ledger,tickets,now):
    """Stable IDs and status transitions; never send historic first-run scores as new."""
    previous=previous or {}
    cutoff=moment(now)-dt.timedelta(days=MAX_DAYS)
    events={e["id"]:e for e in previous.get("events",[]) if moment(e["observed_at"])>=cutoff}
    state={k:v for k,v in previous.get("ticket_state",{}).items() if moment(v["at"])>=cutoff}
    def add(kind,at,title,detail,route,identity,**fields):
        if moment(at)<cutoff or moment(at)>moment(now):return
        eid=event_id(kind,*identity)
        events.setdefault(eid,{"id":eid,"kind":kind,"observed_at":at,"title":title,"detail":detail,"route":route,**fields})
        # Enrich previously issued alerts in place; never change their original text or ID.
        if "record" in fields:events[eid]["record"]=fields["record"]
    day=report["date"]
    edition_at=report.get("edition_generated_at") or now
    if report.get("matches") and report.get("status")!="source_unavailable":
        add("edition",edition_at,"Daily edition published",f"{day} · frozen pre-match forecasts available.","matches",[day])
    for key,t in sorted(tickets.items()):
        if not t.get("legs"):continue
        issued=t["generated_at"]
        if moment(issued)<cutoff:continue
        label=t.get("label","Recorded parlay")
        earliest=min(l["start"] for l in t["legs"])
        route={"corner_mega":"corners","builder":"builders","btts_win":"combinations"}.get(t.get("kind"),"parlays")
        ref={"type":"ticket","date":t.get("date"),"generated_at":issued,"kind":t.get("kind","standard"),"tier":t.get("tier"),"slot":t.get("slot",1),"minimum_quoted_decimal":t.get("minimum_quoted_decimal")}
        for old_event in events.values():
            if old_event["kind"]=="ticket_settled" and any(old_event["id"]==event_id("ticket_settled",key,status,old_event["observed_at"]) for status in (*TERMINAL,"pending")):old_event["record"]=ref
        add("ticket_published",issued,label+" published",f"{len(t['legs'])} fixtures · {t['joint_estimate']:.1%} model estimate. "+("Reported price product at publication." if t.get("quoted_combined_decimal") else "Bookmaker price unverified."),route,[key,issued],expires_at=earliest,record=ref)
        status=t.get("status","pending");old=state.get(key)
        if status in TERMINAL and (not old or old["status"]!=status):
            # On bootstrap display only currently known status, not a fictional earlier settlement time.
            if old or moment(issued)>=moment(now)-dt.timedelta(days=1):
                add("ticket_settled",now,label+" · "+status.title(),"Recorded ticket status; see archive for selections and results.",route,[key,status,now],record=ref)
        elif old and old["status"] in TERMINAL and status=="pending":
            add("ticket_settled",now,label+" · settlement revised","Ticket has returned to pending after a correction.",route,[key,status,now],record=ref)
        state[key]={"status":status,"at":now}
    for key,r in ledger.items():
        s=r.get("settled")
        if not s or not s.get("settled_at"):continue
        at=s["settled_at"]
        add("match_final",at,r["home"]+" "+str(s["home"])+" – "+str(s["away"])+" "+r["away"],
            "Corrected recorded final score." if r.get("settlement_corrections") else "Recorded final score.","matches",[key,at,s["home"],s["away"]],record={"type":"match","key":key,"date":day_of(r) if r.get("start") else day})
    items=sorted(events.values(),key=lambda x:(x["observed_at"],x["id"]),reverse=True)[:MAX_EVENTS]
    return {"schema":SCHEMA,"events":items,"ticket_state":state}

def select_digest(events,delivered,now):
    cutoff=moment(now)-dt.timedelta(hours=3)
    eligible=[]
    for e in events:
        if e["id"] in delivered or e["kind"] not in {"edition","ticket_published","ticket_settled"}:continue
        if not cutoff<=moment(e["observed_at"])<=moment(now):continue
        if e.get("expires_at") and moment(e["expires_at"])<=moment(now):continue
        eligible.append(e)
    return sorted(eligible,key=lambda x:(x["observed_at"],x["id"]))[:12]

def message(events):
    # Plain text, no markup or provider-controlled links.
    lines=["MatchMetric AI · Forecast and result updates",""]
    for e in events:
        lines.extend([str(e["title"])[:140],str(e["detail"])[:220],""])
    lines.extend(["Probabilistic sports research. No guaranteed results or in-play offers.",WEB])
    # Telegram's limit is 4096 characters; leave headroom for Unicode.
    result="\n".join(lines)
    return result if len(result)<=3500 else result[:3300]+"\n\n"+WEB

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def send(token,chat,text):
    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+",token) or not re.fullmatch(r"(?:@[A-Za-z0-9_]{5,}|-?[0-9]+)",chat):
        return False
    try:
        # Never log URLs, chat IDs, errors or returned Telegram data.
        payload=json.dumps({"chat_id":chat,"text":text,"allow_paid_broadcast":False,"link_preview_options":{"is_disabled":True}}).encode()
        req=urllib.request.Request("https://api.telegram.org/bot"+token+"/sendMessage",data=payload,headers={"Content-Type":"application/json"},method="POST")
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=20) as res:
            obj=json.loads(res.read(100_001))
            return obj.get("ok") is True and isinstance(obj.get("result",{}).get("message_id"),int)
    except Exception:return False

def telegram(root,now,sender=send):
    if os.getenv("ENABLE_TELEGRAM","").lower()!="true":return "disabled"
    token=os.getenv("TELEGRAM_BOT_TOKEN","");chat=os.getenv("TELEGRAM_CHAT_ID","").strip()
    if not token or not chat:return "missing configuration"
    dashboard=json.loads((root/"site/data/dashboard.json").read_text())
    if not dashboard.get("generated_at") or moment(now)-moment(dashboard["generated_at"])>dt.timedelta(hours=3):return "stale snapshot"
    path=root/"state/telegram-delivery.json"
    old=json.loads(path.read_text()) if path.exists() else {}
    delivered={k:v for k,v in old.items() if moment(v)>=moment(now)-dt.timedelta(days=MAX_DAYS)}
    chosen=select_digest(dashboard.get("notifications",[]),delivered,now)
    if not chosen:return "no new updates"
    if not sender(token,chat,message(chosen)):return "delivery failed"
    delivered.update({e["id"]:now for e in chosen})
    tmp=path.with_suffix(".tmp");tmp.write_text(json.dumps(delivered,sort_keys=True));tmp.replace(path)
    return "sent"

if __name__=="__main__":
    result=telegram(Path(__file__).resolve().parents[1],dt.datetime.now(dt.timezone.utc).isoformat())
    print("Telegram:",result)
    if result in {"delivery failed","missing configuration"}:raise SystemExit(1)
