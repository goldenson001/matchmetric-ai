import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from engine import historical as H,research as R,archive,feed,free_odds,model
from engine.identity import moment
class HistoricalTests(unittest.TestCase):
    def fixture(self):
        # Synthetic rows for parser regression only, never production content.
        return [{"date":"2024-08-01","team1":f"H{i}","team2":f"A{i}","score":{"ft":[2,1]}} for i in range(120)]
    def test_parser_keeps_dates_without_inventing_clock(self):
        rows=self.fixture();rows += [dict(rows[0]),{**rows[1],"score":{"ft":[0,3]}},{"date":"2024-08-01","team1":"Missing","team2":"Score"}]
        r=H.parse(json.dumps({"matches":rows}).encode(),"2024-25","en.1")
        self.assertEqual(len(r["matches"]),119);self.assertEqual(r["duplicates"],1);self.assertEqual(r["conflicting_fixtures"],1);self.assertEqual(r["rejected"],1)
        self.assertNotIn("start",r["matches"][0]);self.assertNotIn("source_local_time",r["matches"][0])
    def test_replay_excludes_same_and_previous_day(self):
        x={"match_date":"2025-01-03","home":"A","away":"B","home_score":1,"away_score":0}
        event=R.to_event(x,"en.1","2024-25")
        records=[R.to_event({**x,"match_date":f"2025-01-0{i}"},"en.1","2024-25") for i in range(1,5)]
        self.assertEqual([r["match_date"] for r in R.eligible(event,records)],["2025-01-01"])
    def test_idempotent_bootstrap(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);state=root/"openfootball";shard=H.parse(json.dumps({"matches":self.fixture()}).encode(),"2024-25","en.1")
            archive.write(root/"bootstrap.json.gz",[shard],True)
            a=H.run(state,limit=0,network=False);b=H.run(state,limit=0,network=False)
            self.assertEqual(a["matches"],120);self.assertEqual(a,b)
    def test_quote_archives_only_real_pre_event_observations(self):
        row={"start":"2026-12-31T23:00:00+00:00"}
        q={"provider":"Test via The Odds API","observed_at":"2026-12-31T20:00:00+00:00","retrieved_at":"2026-12-31T20:05:00+00:00","market":"result","prices":{"home":{"decimal":2.1}}}
        archive.record_quote(row,q);archive.record_quote(row,{**q,"retrieved_at":"2026-12-31T20:06:00+00:00"});archive.record_quote(row,{**q,"retrieved_at":"2027-01-01T00:00:00+00:00"})
        self.assertEqual(len(row["quote_observations"]),1)
        self.assertFalse(free_odds.trusted_quote({"quote":{"observed_at":None}},"2026-12-31T20:06:00+00:00"))
        with self.assertRaises(ValueError):moment(None)
    def test_timestamp_unknown_is_not_fresh(self):
        q=feed.extract_quote({"odds":[{"provider":{"name":"Test"},"moneyline":{"home":{"odds":"+110"}}}]})
        self.assertIsNone(q["observed_at"]);self.assertIn("retrieved_at",q)
