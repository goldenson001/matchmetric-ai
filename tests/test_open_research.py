import unittest
from engine.open_research import event,prices,odds_benchmark,chart_benchmark,HASHES
import datetime as dt

def odds_event(i=1,league="england-premier-league",home="A",away="B",h=2,a=1,shootout="false"):
    return {"event_id":str(i),"league_slug":league,"home_team":home,"away_team":away,"home_score":str(h),"away_score":str(a),
            "kickoff_utc":"2026-01-01T12:00:00Z","result":"home" if h>a else "away" if a>h else "draw","shootout":shootout}

class OpenResearchTests(unittest.TestCase):
    def test_exact_quote_and_no_fake_price(self):
        r=odds_event();e=event(r)
        q={**r,"bookmaker":"Bet365","market":"ML","price_home":"2","price_draw":"3","price_away":"4"}
        self.assertEqual(prices(q,e),{"home":2.,"draw":3.,"away":4.})
        self.assertIsNone(prices({**q,"market":"BTTS"},e))
        with self.assertRaises(ValueError):prices({**q,"home_team":"Other"},e)
        with self.assertRaises(ValueError):prices({**q,"price_home":"nan"},e)
    def test_shootout_exclusion(self):
        self.assertIsNone(event(odds_event(league="usa-nhl",h=2,a=2,shootout="true")))
    def test_duplicate_event_fails(self):
        with self.assertRaises(ValueError):odds_benchmark([odds_event(),odds_event()],[])
    def test_chronological_half_time_and_duplicate(self):
        rows=[]
        for i in range(30):
            d=(dt.date(2026,1,1)+dt.timedelta(days=i)).isoformat()
            rows.append({"league":"x","match_date":d,"home_team":"A","away_team":"B","ht_result":"1:0","ft_result":"2:1","home_goals":"2","away_goals":"1"})
        v=chart_benchmark(rows+[rows[0],{**rows[1],"ht_result":"9:0"}])
        self.assertEqual(v["valid"],30)
        self.assertEqual(v["invalid"],1)
        self.assertEqual(v["n"],9)
        self.assertEqual(v["combination_frequencies"]["btts_home_win"],1.)
    def test_hash_length(self):
        self.assertTrue(all(len(x)==64 for x in HASHES.values()))

class ProspectiveOddsTests(unittest.TestCase):
    def test_exact_btts_and_totals(self):
        from engine.free_odds import market_quotes
        now="2026-12-31T12:00:00Z";start="2026-12-31T18:00:00Z"
        f={"home":"A","away":"B","start":start}
        e={"home_team":"A","away_team":"B","commence_time":start,"bookmakers":[{"title":"Test","last_update":now,"markets":[
            {"key":"btts","outcomes":[{"name":"Yes","price":2.1},{"name":"No","price":1.8}]},
            {"key":"totals","outcomes":[{"name":"Over","point":2.5,"price":2},{"name":"Under","point":2.5,"price":1.9},{"name":"Under","point":3.5,"price":1.5}]}]}]}
        q=market_quotes(f,e,now)
        self.assertEqual({x["market"] for x in q},{"btts","total_2.5"})
        self.assertEqual(q[1]["prices"]["no"]["decimal"],1.9)
        self.assertEqual(market_quotes(f,e,"2026-12-31T18:00:00Z"),[])
    def test_separate_markets_retained_and_evaluated(self):
        from engine.archive import record_quote,quoted_market_performance
        now="2026-12-31T12:00:00Z";start="2026-12-31T18:00:00Z"
        row={"sport":"football","start":start,"settled":True,"markets":[{"id":"btts","actual":"yes","outcomes":[{"id":"yes","p":.6},{"id":"no","p":.4}]}]}
        q={"provider":"Test via The Odds API","prices":{"yes":{"decimal":2},"no":{"decimal":2}},"observed_at":now,"retrieved_at":now,"market":"btts"}
        record_quote(row,q);record_quote(row,{**q,"market":"total_2.5"});record_quote(row,q)
        self.assertEqual(len(row["quote_observations"]),2)
        v=quoted_market_performance([row])["football:btts"]
        self.assertEqual(v["n"],1);self.assertAlmostEqual(v["model_brier"],.16);self.assertAlmostEqual(v["market_brier"],.25)

class InjurySourceTests(unittest.TestCase):
    def test_only_prematch_timestamped_and_future_observed(self):
        from engine.nfl_open_data import analyze
        game={"season":"2024","game_type":"REG","week":"1","gameday":"2024-09-05","gametime":"20:20","home_team":"KC","away_team":"BAL","game_id":"x"}
        r={"season":"2024","game_type":"REG","week":"1","team":"KC","gsis_id":"x","report_status":"Out"}
        rows=[{**r,"date_modified":"2024-09-05T20:00:00Z"},{**r,"gsis_id":"y","date_modified":"2024-09-06T02:00:00Z"},{**r,"gsis_id":"z"}]
        report=analyze(rows,[game],2024,"2024-09-05T20:30:00Z")
        self.assertEqual(report["timestamped_pre_kickoff_rows"],1)
        self.assertEqual(report["upcoming_team_reports"][0]["status_counts"]["out"],2)
        report=analyze(rows,[game],2024,"2024-09-06T03:00:00Z")
        self.assertEqual(report["upcoming_team_reports"],[])

class BttsResearchTests(unittest.TestCase):
    def test_sample_rejects_unverified_zip(self):
        from engine.btts_price_research import read_sample
        with self.assertRaises(ValueError):read_sample(b"not the source")
    def test_late_price_exclusion(self):
        from engine.btts_price_research import analyze
        match={"op_id":"x","home_goals":"2","away_goals":"1","match_date":"2024-09-01","kickoff_time":"16:00","home_team":"A","away_team":"B","ft_result":"2:1"}
        q={**match,"bookmaker":"bwin.fr","open_at":"2024-08-31T12:00:00Z","close_at":"2024-09-01T16:00:00Z","close_yes":"2","close_no":"2"}
        result=analyze({"matches.csv":[match],"odds_bts.csv":[q],"odds_ou.csv":[]})
        self.assertEqual(result["excluded_quotes"]["btts"],1)
        self.assertEqual(result["markets"],{})
