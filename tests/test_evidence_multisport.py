"""Synthetic source parser and selection regression fixtures."""
import unittest,io,zipfile
from engine import evidence,multisport,run,model
from test_engine import e
class EvidenceTests(unittest.TestCase):
    def test_exact_outcome_and_confidence_required(self):
        x={"confidence_bins":{"home:9":{"n":40,"wins":38},"home:8":{"n":40,"wins":15},"away:9":{"n":19,"wins":19}}}
        self.assertTrue(evidence.qualify(x,"home",.92))
        self.assertIsNone(evidence.qualify(x,"home",.82))
        self.assertIsNone(evidence.qualify(x,"away",.92))
        self.assertIsNone(evidence.qualify({"n":1000},"home",.92))
    def test_reschedule_preserves_original_and_voids(self):
        a=e(1,"A","B");a["key"]=model.event_key(a);a["start"]="2026-12-31T19:00:00+00:00";a["markets"]=[]
        ledger={a["key"]:a}
        b={**a,"start":"2027-01-01T19:00:00+00:00"}
        k=run.reconcile_key(b,ledger,"2026-12-31T12:00:00+00:00")
        self.assertNotEqual(k,a["key"]);self.assertEqual(a["superseded_by"],k)
        self.assertEqual(a["start"],"2026-12-31T19:00:00+00:00")
        row={**b,"key":k,"fixture_key":a["key"],"markets":[]};row.pop("inactive",None);row.pop("superseded_by",None);ledger[k]=row
        final={**b,"status":"final","home_score":2,"away_score":1}
        run.settle(ledger,[final]);self.assertNotIn("settled",a);self.assertEqual(row["settled"]["home"],2)
        ticket={"legs":[{"event_key":a["key"],"market_id":"result","outcome_id":"home"}],"status":"lost","tier":"higher"}
        run.performance(ledger,{"t":ticket});self.assertEqual(ticket["status"],"void")
    def test_nfl_and_nba_filters(self):
        raw=b"season,game_type,game_id,gameday,home_team,away_team,home_score,away_score,location\n2025,REG,1,2025-09-01,A,B,20,20,Neutral\n2025,REG,2,2025-09-02,A,B,,,Home\n2025,POST,3,2025-09-03,A,B,10,20,Home\n"
        rows=multisport.parse_nfl(raw)["2025"];self.assertEqual(len(rows),1);self.assertTrue(rows[0]["neutral"])
        raw=b"lg_id,game_location,is_playoffs,year_id,date_game,game_id,team_id,opp_id,pts,opp_pts\nNBA,H,0,2015,1/1/2015,x,A,B,100,90\nNBA,A,0,2015,1/1/2015,x,B,A,90,100\n"
        self.assertEqual(len(multisport.parse_nba(raw)["2015"]),1)
    def test_retrosheet_exclusions(self):
        raw=io.BytesIO()
        with zipfile.ZipFile(raw,"w") as z:z.writestr("GL2025.TXT","20250401,0,Tu,A,AL,1,B,NL,1,2,3,,D,,,\n20250402,0,We,A,AL,2,B,NL,2,3,4,,D,completed,,\n")
        self.assertEqual(len(multisport.parse_mlb(raw.getvalue(),2025)["2025"]),1)
