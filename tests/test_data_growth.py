import unittest
from engine import college_history as C,availability as A,model as M
class CollegeTests(unittest.TestCase):
 def setUp(self):
  self.now="2026-12-31T12:00:00Z";self.r={"game_id":1,"date":"2026-12-30T12:00:00Z","home_id":2,"away_id":3,"home_display_name":"A","away_display_name":"B","home_score":90,"away_score":70,"status_type_completed":True,"status_type_name":"STATUS_FINAL","status_type_state":"post","neutral_site":False,"time_valid":True,"season":2027}
 def test_final_only_and_exact_conflict(self):
  k="mens-college-basketball";a,_=C.parse([self.r,{**self.r,"game_id":2,"status_type_completed":False},{**self.r,"game_id":3,"date":"2026-12-31T11:00:00Z"}],k,2027,self.now)
  self.assertEqual(len(a),1)
  m,v=C.merge(a,[{**a[0],"home_score":80}]);self.assertEqual(m,[]);self.assertEqual(v["conflicting_event_ids"],1)
  self.assertEqual(M.model_team(a[0],"home"),M.model_team({**a[0],"home":"Changed name"},"home"))
 def test_source_no_duplicate(self):
  a,_=C.parse([self.r],"mens-college-basketball",2027,self.now);m,v=C.merge(a,a);self.assertEqual(len(m),1);self.assertEqual(v["matched"],1)
class AvailabilityTests(unittest.TestCase):
 def test_only_exact_prematch_observation(self):
  f={"league":"eng.1","id":"1","home_id":"2","away_id":"3","start":"2026-12-31T18:00:00Z","key":"eng.1:1"}
  data={"header":{"competitions":[{"id":"1","date":f["start"],"status":{"type":{"state":"pre"}},"competitors":[{"homeAway":"home","team":{"id":"2"}},{"homeAway":"away","team":{"id":"3"}}]}]},
        "rosters":[{"homeAway":"home","team":{"id":"2"},"roster":[{"starter":True,"athlete":{"id":str(i)}} for i in range(11)]},{"homeAway":"away","team":{"id":"3"},"roster":[]}]}
  obs=A.parse_lineup(f,data,"2026-12-31T17:00:00Z")
  self.assertEqual(obs["status"],"not_complete");A.attach(f,obs);A.attach(f,obs);self.assertEqual(len(f["availability_observations"]),1)
  self.assertIsNone(A.parse_lineup(f,data,f["start"]))
  self.assertIsNone(A.parse_lineup({**f,"id":"9"},data,"2026-12-31T17:00:00Z"))
class EuropeanResearchTests(unittest.TestCase):
 def test_awarded_and_late_season_excluded(self):
  from engine.euro_odds_research import parse
  import csv,io
  r={"season":"2025/2026","phase":"Regular season","decided":"","league_id":"1729","home_team_goal":"2","away_team_goal":"1","home_team_api_id":"1","away_team_api_id":"2","kickoff_utc":"2025-09-01 12:00:00","match_api_id":"123","B365H":"2","B365D":"3","B365A":"4"}
  b=io.StringIO();w=csv.DictWriter(b,fieldnames=r);w.writeheader();w.writerows([r,{**r,"match_api_id":"124","decided":"awarded"},{**r,"match_api_id":"125","season":"2026/2027"}])
  groups,n,excluded=parse(b.getvalue().encode());self.assertEqual(n,3);self.assertEqual(len(groups["eng.1"]),1);self.assertEqual(excluded["not_regular_regulation"],1)
  self.assertAlmostEqual(sum(groups["eng.1"][0]["market"].values()),1.)
class OddsCoverageTests(unittest.TestCase):
 def test_football_slot_and_existing_quota(self):
  from engine import free_odds as F
  from collections import Counter
  self.assertEqual(F.SPORTS["ksa.1"],"soccer_saudi_arabia_pro_league")
  c=Counter({"basketball_wncaab":50,"basketball_ncaab":35,"icehockey_nhl":5,"soccer_saudi_arabia_pro_league":3})
  self.assertEqual(F.sport_order(c,True),["soccer_saudi_arabia_pro_league","basketball_wncaab","basketball_ncaab"])
  self.assertEqual(F.sport_order(c,False),["basketball_wncaab","basketball_ncaab","icehockey_nhl"])
