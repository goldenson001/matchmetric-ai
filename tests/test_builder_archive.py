"""Synthetic regression fixtures only, never production content."""
import datetime as dt
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from engine import archive,builder,model,run
from test_engine import e

class BuilderArchiveTests(unittest.TestCase):
    def ctx(self):return {"home_mu":1.8,"away_mu":1.1,"home_matches":12,"away_matches":12}
    def test_joint_probabilities_and_correlation(self):
        c=self.ctx()
        p=builder.probabilities(c)
        self.assertEqual(len(p),25)
        singles={m["id"]:{o["id"]:o["p"] for o in m["outcomes"]} for m in model.football_markets(c)}
        for key,v in p.items():
            legs=builder.TEMPLATES[key]
            self.assertGreaterEqual(v,0)
            self.assertLessEqual(v,min(singles[x["market_id"]][x["outcome_id"]] for x in legs)+1e-6)
        self.assertNotAlmostEqual(p["result:home+btts:yes"],singles["result"]["home"]*singles["btts"]["yes"],places=3)
    def test_templates_settle_exactly(self):
        self.assertTrue(builder.matches(builder.TEMPLATES["result:home+btts:yes"],2,1))
        self.assertFalse(builder.matches(builder.TEMPLATES["result:home+btts:yes"],2,0))
        self.assertTrue(builder.matches(builder.TEMPLATES["dc_1X:yes+total_3.5:no"],1,1))
    def row(self,i,home,away,validated=True):
        t="2026-12-31T23:00:00+00:00"
        c=self.ctx()
        evidence={k:{"n":100,"observed":.6,"confidence_bins":{"yes:"+str(i):{"n":100,"wins":min(100,i*10+5)} for i in range(10)}} for k in builder.TEMPLATES} if validated else {}
        b=builder.build_forecast(c,1,{"builder_markets":evidence},"2026-12-31T10:00:00+00:00","balanced","test")
        return {**e(i,home,away),"league_name":"Test","key":str(i),"start":t,"forecast_at":"2026-12-31T10:00:00+00:00",
                "builder":b,"markets":model.football_markets(c),"context":c}
    def test_ticket_gates_and_immutability(self):
        rows=[self.row(1,"A","B"),self.row(2,"A","C"),self.row(3,"D","E")]
        ledger={}
        now="2026-12-31T12:00:00+00:00"
        cards=builder.select_tickets(rows,"2026-12-31",ledger,{"1","2","3"},now)
        published=[p for p in cards if p["legs"]]
        self.assertTrue(published)
        for p in published:
            self.assertEqual([x["event_key"] for x in p["legs"]],["1","3"])
            self.assertIsNone(p["quoted_combined_decimal"])
            self.assertAlmostEqual(p["fair_decimal"],1/p["joint_estimate"],places=2)
        self.assertEqual(builder.select_tickets([],"2026-12-31",ledger,set(),now)[0 if cards[0]["legs"] else 1].get("legs"),cards[0 if cards[0]["legs"] else 1]["legs"])
        self.assertFalse(any(p["legs"] for p in builder.select_tickets([self.row(1,"A","B",False),self.row(3,"D","E",False)],"2026-12-31",{},{"1","3"},now)))
    def test_builder_ticket_settlement(self):
        x=self.row(1,"A","B");y=self.row(3,"D","E")
        key="result:home+btts:yes"
        ticket={"kind":"builder","tier":"balanced","legs":[{"event_key":"1","market_id":"builder","outcome_id":key},{"event_key":"3","market_id":"builder","outcome_id":key}],"status":"pending"}
        builder.settle_forecast(x,2,1);builder.settle_forecast(y,1,0)
        stats=run.performance({"1":x,"3":y},{"ticket":ticket})
        self.assertEqual(ticket["status"],"lost")
        self.assertEqual(stats["ticket_breakdown"]["builder:balanced"]["lost"],1)
        self.assertEqual(stats["builder_breakdown"][key]["observed"],.5)
    def test_archive_migration_preserves_old_records_and_updates(self):
        row=self.row(1,"A","B");row["start"]="2024-01-01T22:00:00+00:00"
        with tempfile.TemporaryDirectory() as tmp:
            state=Path(tmp)/"state";site=Path(tmp)/"public"
            archive.write(state/"ledger.json.gz",{"old":row},True)
            archive.write(state/"parlays.json.gz",{},True)
            original,_=archive.load(state)
            original["old"]["settled"]={"home":2,"away":1}
            archive.publish(state,site,original,{})
            restored,_=archive.load(state)
            self.assertEqual(restored["old"]["settled"]["home"],2)
            self.assertEqual(restored["old"]["markets"],row["markets"])
            self.assertEqual(archive.read(site/"archive/2024-01-01.json.gz",{})["matches"][0]["key"],"1")
            self.assertTrue((state/"ledger.json.gz").is_file())

class FreeOddsTests(unittest.TestCase):
    def test_strict_fresh_quote_and_no_fake_joint_prices(self):
        from engine import free_odds
        now="2026-12-31T12:00:00+00:00"
        f={"home":"A","away":"B","sport":"football","start":"2026-12-31T18:00:00+00:00"}
        x={"home_team":"A","away_team":"B","commence_time":f["start"],"bookmakers":[{"title":"Test","last_update":now,"markets":[{"key":"h2h","outcomes":[{"name":"A","price":2.1},{"name":"B","price":3},{"name":"Draw","price":3.5}]}]}]}
        self.assertEqual(free_odds.quote_for(f,[x],now)["prices"]["home"]["decimal"],2.1)
        self.assertIsNone(free_odds.quote_for(f,[x,x],now))
        self.assertIsNone(free_odds.quote_for(f,[x],"2026-12-31T15:00:00+00:00"))
    def test_budget_and_disabled_guard(self):
        from engine import free_odds
        with patch.dict("os.environ",{},clear=True),patch.object(free_odds,"request_sport") as req:
            self.assertEqual(free_odds.supplement([],{},lambda x:None)["status"],"not_configured");req.assert_not_called()
        with patch.dict("os.environ",{"ENABLE_FREE_ODDS":"true","THE_ODDS_API_KEY":"fake-test-key"},clear=True),patch.object(free_odds,"request_sport") as req:
            f={"league":"nba","quote":None}
            status=free_odds.supplement([f],{"month":"2026-12","requests":350},lambda x:None,"2026-12-31T12:00:00+00:00")
            self.assertEqual(status["status"],"quota_guard");req.assert_not_called()
