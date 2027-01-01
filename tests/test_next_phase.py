import copy
import datetime as dt
import unittest
from engine import challenger, monitoring, model, corner_replay
UTC=dt.timezone.utc

def game(i,h=80,a=65):
    return {"id":str(i),"home_id":"1","away_id":"2","home":"A","away":"B","league":"mens-college-basketball","sport":"basketball","start":(dt.datetime(2026,1,1,tzinfo=UTC)+dt.timedelta(days=i)).isoformat(),"home_score":h,"away_score":a,"status":"final"}
class ChallengerTests(unittest.TestCase):
    def test_strict_cutoff_and_future_mutation(self):
        rows=[game(i) for i in range(12)]
        event=game(10);issued=event["start"]
        a=challenger.AsOf(rows).forecast(event,issued)
        altered=copy.deepcopy(rows)
        for e in altered[10:]:e["home_score"],e["away_score"]=50,99
        b=challenger.AsOf(altered).forecast(event,issued)
        self.assertEqual(a,b);self.assertEqual(a["team_games"],[10,10])
        self.assertAlmostEqual(a["home_p"]+a["away_p"],1)
    def test_insufficient_and_out_of_order(self):
        r=challenger.AsOf([game(i) for i in range(12)])
        self.assertIsNone(r.forecast(game(3),game(3)["start"]))
        with self.assertRaises(ValueError):r.forecast(game(2),game(2)["start"])
    def test_prospective_counts_pending_and_settled(self):
        r=game(10);r["challenger"]=challenger.AsOf([game(i) for i in range(10)]).forecast(r,r["start"])
        r["markets"]=[model.market("result","Result",[("home","Home",.6),("away","Away",.4)])]
        self.assertEqual(challenger.prospective({"x":r})[r["league"]]["n"],0)
        r["settled"]={"home":80,"away":65};r["markets"][0]["actual"]="home"
        q=challenger.prospective({"x":r})[r["league"]]
        self.assertEqual(q["n"],1);self.assertEqual(q["promotion"],"review_required")
    def test_metrics_pair_and_day_blocks(self):
        v=challenger.metrics([(.6,.7,1,"2026-01-01"),(.4,.2,0,"2026-01-01"),(.8,.9,1,"2026-01-02")])
        self.assertEqual(v["days"],2);self.assertLess(v["challenger_brier"],v["incumbent_brier"])
class MonitoringTests(unittest.TestCase):
    def test_missing_stats_and_strict_quote_cutoff(self):
        r=game(10);r.update(forecast_at=game(9)["start"],settled={"home":80,"away":65})
        m=model.market("result","Result",[("home","Home",.6),("away","Away",.4)]);m["actual"]="home";r["markets"]=[m]
        r["expanded_markets"]=[{**model.binary("corners","Corners","Yes","No",.7),"stat_kind":"corners","actual":None}]
        q={"market":"result","provider":"test","observed_at":r["forecast_at"],"retrieved_at":(dt.datetime.fromisoformat(r["forecast_at"])+dt.timedelta(minutes=1)).isoformat(),"prices":{"home":{"decimal":1.5},"away":{"decimal":3}}}
        r["quote_observations"]=[q]
        d={"generated_at":game(12)["start"],"edition_generated_at":game(12)["start"],"date":"2026-01-13"}
        v=monitoring.report({"r":r,"pending":game(8)}, {},d)
        self.assertEqual(v["same_time_prices"],{});self.assertEqual(v["overdue_scores"]["basketball"],1)
        self.assertEqual(v["unsettled_stats"]["basketball:corners"],1)
        q["retrieved_at"]=r["forecast_at"]
        self.assertEqual(monitoring.report({"r":r},{},d)["same_time_prices"]["basketball:result"]["n"],1)
    def test_zero_corner_evidence_no_tickets(self):
        v=corner_replay.evaluate({})
        self.assertEqual(v["tickets"],0);self.assertIsNone(v["observed"])
