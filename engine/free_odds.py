"""Optional free-tier moneyline supplement. Never creates same-game bundle odds."""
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
        "nba":"basketball_nba","nhl":"icehockey_nhl","mlb":"baseball_mlb","nfl":"americanfootball_nfl",
        "mens-college-basketball":"basketball_ncaab","womens-college-basketball":"basketball_wncaab"}
MONTHLY_LIMIT=350
RUN_LIMIT=3

def quote_for(fixture,events,now):
    clock=moment(now)
    matching=[]
    for e in events:
        try:
            if normalize(e["home_team"])!=normalize(fixture["home"]) or normalize(e["away_team"])!=normalize(fixture["away"]):continue
            if abs((moment(e["commence_time"])-moment(fixture["start"])).total_seconds())<=900:matching.append(e)
        except (TypeError,KeyError,ValueError):continue
    if len(matching)!=1:return None
    for book in matching[0].get("bookmakers",[]):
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
                return {"provider":book["title"]+" via The Odds API","prices":prices,"observed_at":seen,
                        "retrieved_at":now,"market":"result","note":"Provider-reported moneyline, not a same-game quote."}
            except (TypeError,KeyError,ValueError):continue
    return None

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

def trusted_quote(fixture,now):
    try:
        q=fixture["quote"];seen=moment(q["observed_at"])
        return dt.timedelta(0)<=moment(now)-seen<=dt.timedelta(hours=2)
    except (KeyError,ValueError,TypeError,AttributeError):return False

def supplement(fixtures,state,persist,now=None):
    if os.environ.get("ENABLE_FREE_ODDS")!="true" or not os.environ.get("THE_ODDS_API_KEY"):
        return {"status":"not_configured","requests":0,"matched":0}
    now=now or now_iso();month=now[:7]
    if state.get("month")!=month:state.clear();state.update({"month":month,"requests":0})
    counts=Counter(SPORTS.get(family(e["league"])) for e in fixtures if not trusted_quote(e,now))
    counts.pop(None,None)
    requests=matched=0;status="ok"
    for sport,_ in counts.most_common(RUN_LIMIT):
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
            q=quote_for(e,rows,now)
            if q:e["quote"]=q;matched+=1
    return {"status":status,"requests":requests,"matched":matched,"month_requests":state.get("requests",0),"local_month_limit":MONTHLY_LIMIT,"remaining":state.get("remaining")}
