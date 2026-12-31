import unittest, copy
from engine import edition, model, feed
class EditionTests(unittest.TestCase):
    def row(self):
        return {"key":"eng.1:1","league":"eng.1","id":"1","sport":"football","start":"2026-12-31T14:00:00+00:00","home_id":"10","away_id":"11","home":"Home","away":"Away","markets":[{"id":"result","outcomes":[{"id":"home","p":.6},{"id":"draw","p":.2},{"id":"away","p":.2}]}],"context":{"home_form":[]}}
    def test_fixed_edition_and_result_update(self):
        r=self.row();previous={"date":"2026-12-31","generated_at":"2026-12-31T00:15:00+00:00","status":"ready","matches":[r]}
        self.assertTrue(edition.locked(previous,"2026-12-31"));self.assertFalse(edition.locked(previous,"2027-01-01"))
        updated=copy.deepcopy(r);updated["markets"][0]["outcomes"][0]["p"]=.9;updated["markets"][0]["actual"]="away";updated["settled"]={"home":0,"away":1}
        new=edition.fixed_rows(previous,[updated,{"key":"new"}],{})
        self.assertEqual(len(new),1);self.assertEqual(new[0]["markets"][0]["outcomes"],r["markets"][0]["outcomes"])
        self.assertEqual(new[0]["markets"][0]["actual"],"away");self.assertEqual(new[0]["settled"]["away"],1)
        self.assertNotIn("settled",r)
    def test_observation_exact_identity_and_no_regression(self):
        r=self.row();ledger={r["key"]:r};e={**r,"status":"live","home_score":1,"away_score":0}
        edition.observe(ledger,[{**e,"away_id":"wrong"}],"2026-12-31T15:00:00+00:00")
        self.assertNotIn("live_status",r)
        edition.observe(ledger,[e],"2026-12-31T15:00:00+00:00")
        self.assertEqual(r["live_status"]["home"],1)
        edition.observe(ledger,[{**e,"status":"scheduled","home_score":None}],"2026-12-31T15:05:00+00:00")
        self.assertEqual(r["live_status"]["state"],"live")
    def test_live_not_training(self):
        self.assertFalse(model.valid({**self.row(),"status":"live","home_score":2,"away_score":0}))
    def test_fixed_ticket_status_only(self):
        old={"date":"d","kind":"standard","tier":"a","slot":1,"legs":[{"p":.7}],"status":"pending"}
        newer={**old,"legs":[{"p":.8}],"status":"won"}
        self.assertEqual(edition.fixed_cards([old],{"x":newer}),[{**old,"status":"won"}])
    def test_insufficient_fixture_history_visible_without_prediction(self):
        r=self.row();f={**r,"status":"final","start":"2026-12-30T12:00:00+00:00","home_score":2,"away_score":1}
        x=model.display_form(r,[f],"2026-12-31T01:00:00+00:00")
        self.assertEqual(x["home_form"][0]["for"],2);self.assertEqual(x["away_form"][0]["for"],1);self.assertEqual(len(x["h2h"]),1)
    def test_prior_college_history_display_only(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from engine import college_history as C, archive
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);league="mens-college-basketball";now="2026-12-31T14:00:00+00:00"
            archive.write(root/(league+"-2026.json.gz"),{"rows":[{"id":"previous"}]},True)
            archive.write(root/(league+"-2027.json.gz"),{"rows":[{"id":"current"}]},True)
            with patch.object(C,"CACHE",root):
                self.assertEqual(C.display_lookup(now),[{"id":"previous"}])
                self.assertEqual(C.lookup(now),[{"id":"current"}])
