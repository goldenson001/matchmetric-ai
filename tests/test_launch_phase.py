import copy,datetime as dt,unittest
from engine import expanded,model,deep_history,edition,schedule_guard,telegram_check
from test_expanded import final,summary,E

class LaunchPhase(unittest.TestCase):
    def test_completed_summary_before_six_hours(self):
        e=final();now=(dt.datetime.fromisoformat(e["start"])+dt.timedelta(hours=2,minutes=30)).isoformat()
        d=expanded.parse_summary(e,summary(e),now)
        self.assertEqual(d["stats"]["corners"],[7,4])
        # Training remains purged by six hours.
        self.assertEqual(expanded.matching([d],{**e,"start":now},now,"corners"),[])
    def test_partial_cache_retried_and_preserved(self):
        e=final();now="2026-12-29T19:00:00+00:00"
        e["expanded_markets"]=[{**model.binary("stat_corners_total_9.5","Corners","Yes","No",.8,9.5),"stat_kind":"corners"}]
        old=expanded.parse_summary(e,summary(e),now);old["stats"].pop("corners")
        old["stats"]["yellow"]=[1,2]
        cache={expanded.id_of(e):{"start":e["start"],"checked_at":"2026-12-29T17:30:00+00:00","data":old}}
        res=expanded.collect([e],[],cache,now,reader=lambda _:summary(e))
        self.assertEqual(res["requests"],1)
        self.assertEqual(res["settlement_pending"],0)
        self.assertEqual(cache[expanded.id_of(e)]["data"]["stats"]["yellow"],[1,2])
    def test_target_from_archive(self):
        e=final();e["settled"]={"home":2,"away":1,"result_key":expanded.id_of(e),"result_start":e["start"]}
        e["expanded_markets"]=[{"stat_kind":"corners","actual":None}]
        self.assertEqual(len(expanded.settlement_targets({"x":e},"2026-12-29T19:00:00+00:00")),1)
        e["settled"]["result_key"]="wrong"
        self.assertEqual(expanded.settlement_targets({"x":e},"2026-12-29T19:00:00+00:00"),[])
    def test_womens_history_no_mens_names(self):
        e={**E,"league":"aus.w.1","home":"Newcastle Jets","away":"Wellington Phoenix"}
        male={**final(),"league":"aus.1","home":e["home"],"away":e["away"],"home_id":"3","away_id":"4"}
        women={**male,"league":"aus.w.1","home_id":e["home_id"],"away_id":e["away_id"]}
        self.assertFalse(deep_history.supplement(e,[male],[],e["start"])["h2h"])
        self.assertEqual(len(deep_history.supplement(e,[male,women],[],e["start"])["h2h"]),1)
    def test_recovery_guard_local_day(self):
        now="2026-12-31T23:25:00+00:00"
        snapshot={"date":"2027-01-01","status":"partial","matches":[1]}
        self.assertFalse(schedule_guard.should_run(snapshot,now,"schedule","23,49 0 * * *"))
        self.assertTrue(schedule_guard.should_run({**snapshot,"date":"2026-12-31"},now,"schedule","23,49 0 * * *"))
        self.assertTrue(schedule_guard.should_run(snapshot,now,"push",""))
        self.assertTrue(schedule_guard.should_run(snapshot,now,"schedule","7,37 0 * * *"))
    def test_telegram_read_only(self):
        calls=[]
        def read(token,method,payload):
            calls.append(method)
            return {"id":1,"is_bot":True} if method=="getMe" else {"status":"administrator","can_post_messages":True}
        self.assertEqual(telegram_check.check("123:abc","",read),"bot verified; destination not configured")
        self.assertIn("permission confirmed",telegram_check.check("123:abc","@example",read))
        self.assertEqual(calls,["getMe","getMe","getChatMember"])
    def test_live_snapshot_append_only(self):
        e={**E,"key":"r"}
        live={**E,"status":"live","home_score":1,"away_score":0,"status_detail":"45 minutes"}
        ledger={"r":e};now="2027-01-01T17:00:00+00:00"
        edition.observe(ledger,[live],now)
        edition.observe(ledger,[live],now)
        self.assertEqual(len(e["live_observations"]),1)
        edition.observe(ledger,[{**live,"home_score":2}],"2027-01-01T17:01:00+00:00")
        self.assertEqual(len(e["live_observations"]),2)
