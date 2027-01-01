"""Bounded free-tier odds supplement. Never creates same-game bundle odds."""
import datetime as dt
import json
import os
import urllib.parse
import urllib.request
from collections import Counter
from .identity import family, normalize, moment
from .feed import now_iso

SPORTS={"eng.1":"soccer_epl","eng.2":"soccer_efl_champ","esp.1":"soccer_spain_la_liga",
        "ita.1":"soccer_italy_serie_a","fra.1":"soccer_france_ligue_one","ned.1":"soccer_netherlands_eredivisie",
        "por.1":"soccer_portugal_primeira_liga","ol:bl1":"soccer_germany_bundesliga","ol:bl2":"soccer_germany_bundesliga2",
        "uefa.champions":"soccer_uefa_champs_league","uefa.europa":"soccer_uefa_europa_league",
        "ksa.1":"soccer_saudi_arabia_pro_league","bel.1":"soccer_belgium_first_div","sco.1":"soccer_spl","tur.1":"soccer_turkey_super_league","usa.1":"soccer_usa_mls","wnba":"basketball_wnba",
        "nba":"basketball_nba","nhl":"icehockey_nhl","mlb":"baseball_mlb","nfl":"americanfootball_nfl",
        "mens-college-basketball":"basketball_ncaab","womens-college-basketball":"basketball_wncaab"}
MONTHLY_LIMIT=350
RUN_LIMIT=3

def match_event(fixture,events):
    matching=[]
    for e in events:
        try:
            if normalize(e["home_team"])!=normalize(fixture["home"]) or normalize(e["away_team"])!=normalize(fixture["away"]):continue
            if abs((moment(e["commence_time"])-moment(fixture["start"])).total_seconds())<=900:matching.append(e)
        except (TypeError,KeyError,ValueError):continue
    return matching[0] if len(matching)==1 else None

def quotes_for(fixture,events,now):
    clock=moment(now);matched=match_event(fixture,events)
    if not matched:return []
    out=[]
    for book in matched.get("bookmakers",[]):
        for m in book.get("markets",[]):
            if m.get("key")!="h2h":continue
            try:
                seen=m.get("last_update") or book["last_update"]
                if not dt.timedelta(0)<=clock-moment(seen)<=dt.timedelta(hours=2):continue
                names={normalize(fixture["home"]):"home",normalize(fixture["away"]):"away","draw":"draw"}
                prices={}
                for x in m["outcomes"]:
                    k=names.get(normalize(x["name"]));v=x["price"]
                    if k and type(v) in (float,int) and 1<v<=1000:prices[k]={"decimal":v}
                expected={"home","away","draw"} if fixture["sport"] in ("football","american-football") else {"home","away"}
                # NFL moneylines may void ties, which is not the modeled 3-way market.
                if set(prices)!=expected:continue
                out.append({"provider":book["title"]+" via The Odds API","prices":prices,"observed_at":seen,
                        "retrieved_at":now,"market":"result","note":"Provider-reported moneyline, not a same-game quote."})
            except (TypeError,KeyError,ValueError):continue
    return out

def quote_for(fixture,events,now):
    return next(iter(quotes_for(fixture,events,now)),None)

def price_refresh_due(state,now):
    return state.get("priced_refresh_day")!=now[:10] or (state.get("priced_refresh_count",0)<2 and state.get("priced_refresh_at") and moment(now)-moment(state["priced_refresh_at"])>=dt.timedelta(hours=6))

def mark_price_refresh(state,now):
    count=state.get("priced_refresh_count",0) if state.get("priced_refresh_day")==now[:10] else 0
    state.update(priced_refresh_day=now[:10],priced_refresh_count=count+1,priced_refresh_at=now)

def request_sport(sport,key):
    url="https://api.the-odds-api.com/v4/sports/"+sport+"/odds?"+urllib.parse.urlencode({"apiKey":key,"regions":"us" if sport.startswith(("basketball_","icehockey_","baseball_","americanfootball_")) else "eu","markets":"h2h","oddsFormat":"decimal"})
    # No retry or URL/error logging; key never leaves the runner's secret environment.
    with urllib.request.urlopen(url,timeout=15) as response:
        raw=response.read(5_000_001)
        if len(raw)>5_000_000:raise ValueError("response limit")
        data=json.loads(raw)
        if not isinstance(data,list):raise ValueError("invalid payload")
        remaining=response.headers.get("x-requests-remaining")
        return data,int(remaining) if remaining is not None else None

def request_markets(sport,event_id,key):
    # Both markets cost at most two single-region credits. The event ID comes
    # only from an exact matched provider fixture; no user-controlled URL.
    url="https://api.the-odds-api.com/v4/sports/"+sport+"/events/"+urllib.parse.quote(event_id,safe="")+"/odds?"+urllib.parse.urlencode({"apiKey":key,"regions":"eu","markets":"btts,totals","oddsFormat":"decimal"})
    with urllib.request.urlopen(url,timeout=15) as response:
        raw=response.read(5_000_001)
        if len(raw)>5_000_000:raise ValueError("response limit")
        data=json.loads(raw);remaining=response.headers.get("x-requests-remaining")
        if not isinstance(data,dict):raise ValueError("invalid event payload")
        return data,int(remaining) if remaining is not None else None

def market_quotes(fixture,event,now):
    if not match_event(fixture,[event]) or moment(now)>=moment(fixture["start"]):return []
    out={}
    for book in event.get("bookmakers",[]):
        for m in book.get("markets",[]):
            try:
                key=m["key"];mid={"btts":"btts","totals":"total_2.5"}.get(key)
                if not mid or (mid,book.get("title")) in out:continue
                seen=m.get("last_update") or book["last_update"]
                if not dt.timedelta(0)<=moment(now)-moment(seen)<=dt.timedelta(hours=2):continue
                names={"yes":"yes","no":"no"} if key=="btts" else {"over":"yes","under":"no"}
                prices={}
                for x in m["outcomes"]:
                    if key=="totals" and x.get("point")!=2.5:continue
                    k=names.get(normalize(x["name"]));v=x["price"]
                    if k and type(v) in (float,int) and 1<v<=1000:prices[k]={"decimal":v}
                if set(prices)!={"yes","no"}:continue
                out[(mid,book.get("title"))]={"provider":book["title"]+" via The Odds API","prices":prices,"observed_at":seen,"retrieved_at":now,"market":mid,
                          "note":"Actual single-market quote; not a combined bookmaker price."}
            except (TypeError,KeyError,ValueError):continue
    return list(out.values())

def trusted_quote(fixture,now):
    try:
        q=fixture["quote"];seen=moment(q["observed_at"])
        return dt.timedelta(0)<=moment(now)-seen<=dt.timedelta(hours=2)
    except (KeyError,ValueError,TypeError,AttributeError):return False

def sport_order(counts,extra_due):
    ranked=[s for s,_ in counts.most_common()]
    if extra_due:
        football=next((s for s in ranked if s.startswith("soccer_")),None)
        if football:ranked=[football]+[s for s in ranked if s!=football]
    return ranked[:RUN_LIMIT]

def supplement(fixtures,state,persist,now=None):
    if os.environ.get("ENABLE_FREE_ODDS")!="true" or not os.environ.get("THE_ODDS_API_KEY"):
        return {"status":"not_configured","requests":0,"matched":0}
    fixed_clock=now is not None;now=now or now_iso();month=now[:7]
    if state.get("month")!=month:state.clear();state.update({"month":month,"requests":0})
    counts=Counter(SPORTS.get(family(e["league"])) for e in fixtures if not trusted_quote(e,now))
    counts.pop(None,None)
    requests=matched=additional=0;status="ok";event_candidates=[]
    for sport in sport_order(counts,state.get("extra_day")!=now[:10]):
        if state.get("requests",0)>=MONTHLY_LIMIT or state.get("remaining",500)<=25:
            status="quota_guard";break
        state["requests"]=state.get("requests",0)+1;persist(state);requests+=1
        try:
            rows,remaining=request_sport(sport,os.environ["THE_ODDS_API_KEY"])
            if remaining is None:status="quota_header_missing";break
            state["remaining"]=remaining;persist(state)
        except Exception:
            status="partial";continue
        for e in fixtures:
            if trusted_quote(e,now) or SPORTS.get(family(e["league"]))!=sport:continue
            quotes=quotes_for(e,rows,now if fixed_clock else now_iso())
            if quotes:e["quote"]=quotes[0];e["moneyline_quotes"]=quotes;matched+=1
            if e.get("sport")=="football":
                event=match_event(e,rows)
                if event and isinstance(event.get("id"),str):event_candidates.append((e,sport,event["id"]))
    # At most one extra event per UTC day and two credits, within existing limit.
    # Reserve credits before requesting, even if response fails or returns empty.
    if status!="quota_header_missing" and event_candidates and state.get("extra_day")!=now[:10] and state.get("requests",0)+2<=MONTHLY_LIMIT and state.get("remaining",0)>27:
        fixture,sport,event_id=min(event_candidates,key=lambda x:x[0]["start"])
        state["extra_day"]=now[:10];state["requests"]+=2;persist(state);requests+=2
        try:
            event,remaining=request_markets(sport,event_id,os.environ["THE_ODDS_API_KEY"])
            if remaining is not None:
                state["remaining"]=remaining;persist(state)
                if event.get("id")==event_id:
                    fixture["market_quotes"]=market_quotes(fixture,event,now if fixed_clock else now_iso())
                    additional=len(fixture["market_quotes"])
            else:status="quota_header_missing"
        except Exception:status="partial"
    return {"status":status,"requests":requests,"matched":matched,"additional_market_quotes":additional,"month_requests":state.get("requests",0),"local_month_limit":MONTHLY_LIMIT,"remaining":state.get("remaining")}
