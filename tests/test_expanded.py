import copy,datetime as dt,unittest
from engine import expanded,model,release_check,availability
NOW="2027-01-01T04:00:00+00:00"
E={"id":"100","league":"eng.2","sport":"football","source":"ESPN public scoreboard","start":"2027-01-01T16:00:00+00:00","home_id":"1","away_id":"2","home":"Home","away":"Away","status":"scheduled"}
def final():
    return {**E,"id":"99","start":"2026-12-29T16:00:00+00:00","status":"final","home_score":2,"away_score":1}
def summary(e):
    def team(s,score,half):return {"homeAway":s,"team":{"id":e[s+"_id"]},"score":str(score),"linescores":[{"value":half},{"value":score-half}]}
    return {"header":{"competitions":[{"id":e["id"],"date":e["start"],"status":{"type":{"state":"post","completed":True,"description":"Full Time"}},"competitors":[team("home",2,1),team("away",1,0)]}]},
        "boxscore":{"teams":[{"team":{"id":"1"},"statistics":[{"name":"wonCorners","displayValue":"7"},{"name":"totalShots","value":12},{"name":"shotsOnTarget","value":5}]},{"team":{"id":"2"},"statistics":[{"name":"wonCorners","displayValue":"4"},{"name":"totalShots","value":8},{"name":"shotsOnTarget","value":3}]}]},
        "rosters":[{"homeAway":"home","team":{"id":"1"},"roster":[{"starter":True,"athlete":{"id":"88","displayName":"Example Player"},"stats":[{"name":"totalGoals","value":1},{"name":"goalAssists","value":0}]}]}]}
class ExpandedTest(unittest.TestCase):
    def test_summary_exact_identity_and_missing_stat(self):
        e=final();d=summary(e);r=expanded.parse_summary(e,d,NOW)
        self.assertEqual(r["stats"]["corners"],[7,4]);self.assertEqual(r["stats"]["half"],[1,0]);self.assertEqual(r["stats"]["htft"],[1,0,2,1])
        self.assertNotIn("yellow",r["stats"]);self.assertEqual(r["players"]["88"]["stats"]["assist"],0)
        self.assertIsNone(expanded.parse_summary({**e,"away_id":"999"},d,NOW))
        self.assertIsNone(expanded.parse_summary(e,d,e["start"]))
        d["header"]["competitions"][0]["status"]["type"]["description"]="After extra time"
        self.assertIsNone(expanded.parse_summary(e,d,NOW))
    def test_score_probability_and_settlement(self):
        r={**E,"builder":{"context":{"home_mu":1.5,"away_mu":1.1},"calibration_power":1}}
        expanded.attach(r,{},NOW);self.assertGreater(len(r["expanded_markets"]),70)
        old=copy.deepcopy(r)
        expanded.attach(r,{},"2027-01-01T05:00:00+00:00");self.assertEqual(old,r)
        r["settled"]={"home":2,"away":1};expanded.attach(r,{},"2027-01-02T00:00:00+00:00")
        self.assertTrue(release_check.extra_preserved(old,r))
        m=next(x for x in r["expanded_markets"] if x["id"]=="ext_btts_yes_over_2.5")
        self.assertEqual(m["actual"],"yes");self.assertTrue(all(abs(sum(o["p"] for o in x["outcomes"])-1)<1e-5 for x in r["expanded_markets"]))
        past={**E,"builder":old["builder"]};expanded.attach(past,{},E["start"]);self.assertEqual(past["expanded_markets"],[])
    def test_stat_history_cutoff_and_player(self):
        r=expanded.parse_summary(final(),summary(final()),NOW)
        rows=[{**r,"id":str(i),"start":(dt.datetime(2026,12,1,tzinfo=dt.timezone.utc)+dt.timedelta(days=i)).isoformat()} for i in range(24)]
        self.assertFalse(expanded.stat_predictions(E,rows[:4],NOW))
        ms=expanded.stat_predictions(E,rows,NOW)
        self.assertTrue(any(x["stat_kind"]=="corners" for x in ms));self.assertFalse(any(x["stat_kind"]=="yellow" for x in ms))
        self.assertTrue(all(abs(sum(o["p"] for o in x["outcomes"])-1)<1e-5 for x in ms))
        m=next(x for x in ms if x["id"]=="stat_corners_total_9.5")
        self.assertEqual(expanded.actual(m,{"settled":{"home":2,"away":1}},r),"yes")
        self.assertEqual(expanded.stat_predictions(E,rows+[{**r,"start":E["start"]}],NOW),ms)
        self.assertEqual(expanded.player_predictions(E,rows,NOW,None),[])
        lineup={"status":"reported_starting_elevens","starters":{"home":[{"id":"88","name":"Example Player"}]}}
        ps=expanded.player_predictions(E,rows,NOW,lineup);self.assertEqual(len(ps),3)
        self.assertIsNone(expanded.actual(ps[0],{"settled":{"home":2,"away":1}},{**r,"players":{}}))
if __name__=="__main__":unittest.main()
