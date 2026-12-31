"""Synthetic regressions for joint events and immutable ticket series."""
import unittest
from engine import builder,evidence,tickets
class ExpansionTests(unittest.TestCase):
    def test_exact_joint_events(self):
        p=builder.probabilities({"home_mu":1.6,"away_mu":1.2})
        self.assertAlmostEqual(p["dc_12:yes+btts:yes"],sum(p[k] for k in builder.WIN_KEYS),places=10)
        self.assertAlmostEqual(p["dc_1X:yes+btts:yes"],p["result:home+btts:yes"]+p["result:draw+btts:yes"],places=10)
        for h,a,expected in [(1,1,False),(2,1,True),(1,2,True),(3,0,False)]:
            self.assertEqual(builder.matches(builder.TEMPLATES["btts:yes+total_2.5:yes"],h,a),expected)
            self.assertEqual(builder.matches(builder.TEMPLATES["dc_12:yes+btts:yes"],h,a),expected)
    def test_disjoint_tickets_and_frozen_slots(self):
        def leg(i,p=.8):
            return {"event_key":str(i),"home":str(2*i),"away":str(2*i+1),"sport":"football","outcome_id":"home","p":p,"qualification":{"wilson_lower":p-.1}}
        rows=[leg(i) for i in range(8)]
        ledger={};tiers=[("one","One",.7,1.001,2),("two","Two",.7,1.001,2)]
        cards=tickets.compose(rows,"2026-01-01",ledger,"standard",tiers,"2026-01-01T01:00:00+00:00")
        self.assertEqual(len(ledger),4)
        self.assertEqual(len({l["event_key"] for t in ledger.values() for l in t["legs"]}),8)
        prior=dict(ledger);tickets.compose(rows,"2026-01-01",ledger,"standard",tiers,"2026-01-01T02:00:00+00:00")
        self.assertEqual(ledger,prior)
        for t in cards:
            if t["legs"]:self.assertAlmostEqual(t["joint_estimate"],.64)
    def test_historical_evidence_never_overrides_failed_live_bin(self):
        x={"confidence_bins":{"yes:4":{"n":25,"wins":1}},"historical_confidence_bins":{"yes:4":{"n":100,"wins":60}},"historical_source":"test only"}
        self.assertIsNone(evidence.qualify(x,"yes",.45))
        x["confidence_bins"]["yes:4"]["n"]=5
        self.assertEqual(evidence.qualify(x,"yes",.45)["source"],"test only")
    def test_mixed_sport_tickets(self):
        def leg(i,sport):
            return {"event_key":str(i),"home":"A","away":"B","sport":sport,"outcome_id":"home","p":.9,"qualification":{"wilson_lower":.8}}
        rows=[leg(1,"football"),leg(2,"basketball"),leg(3,"hockey"),leg(4,"baseball")]
        ledger={}
        tickets.compose(rows,"2026-01-01",ledger,"standard",[("one","One",.85,1.001,2)],"2026-01-01T01:00:00+00:00")
        self.assertEqual(len(ledger),2)
        self.assertEqual({l["sport"] for t in ledger.values() for l in t["legs"]},{"football","basketball","hockey","baseball"})
    def test_portfolio_pending_and_void(self):
        rows=[{"date":"d","kind":"standard","legs":[{}],"status":"won"},{"date":"d","kind":"standard","legs":[{}],"status":"lost"},{"date":"e","kind":"standard","legs":[{}],"status":"pending"},{"date":"f","kind":"standard","legs":[{}],"status":"void"}]
        r=tickets.portfolio(rows)["standard"];self.assertEqual((r["days_complete"],r["days_any_win"],r["days_pending"]),(1,1,1))
    def test_legacy_additions_do_not_rewrite_old(self):
        c={"home_mu":1.6,"away_mu":1.2,"home_matches":10,"away_matches":10}
        b=builder.build_forecast(c,1,{},"2026-01-01T01:00:00+00:00","balanced","old")
        b["combinations"]=[x for x in b["combinations"] if x["id"] not in builder.OVER_KEYS|{"dc_12:yes+btts:yes"}]
        original=list(b["combinations"])
        r={"builder":b,"start":"2026-01-01T20:00:00+00:00"}
        builder.extend_forecast(r,"2026-01-01T10:00:00+00:00")
        self.assertEqual(b["combinations"][:25],original)
        self.assertEqual(len(b["combinations"]),27)
        self.assertTrue(all(not x["validation"] for x in b["combinations"][25:]))
