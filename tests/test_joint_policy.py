import unittest
from engine import tickets, evidence, builder, feed
import datetime as dt
class JointPolicyTests(unittest.TestCase):
    def leg(self,i,p,observed=None):
        return {"event_key":str(i),"home":str(2*i),"away":str(2*i+1),"sport":"football","outcome_id":"yes","p":p,
                "qualification":{"wilson_lower":p-.1,"observed":p if observed is None else observed}}
    def test_tier_is_joint_and_exact_leg_count(self):
        rows=[self.leg(i,p) for i,p in enumerate([.90,.89,.82,.80,.75,.66,.60,.59])]
        ledger={}
        cards=tickets.compose(rows,"d",ledger,"standard",tickets.POLICIES["standard"],"now")
        self.assertTrue(any(x["legs"] for x in cards))
        for t in ledger.values():
            self.assertEqual(len(t["legs"]),2)
            self.assertGreaterEqual(t["joint_estimate"],t["target_min"])
            self.assertLessEqual(t["joint_estimate"],t["target_max"])
            self.assertTrue(all(x["p"]>=t["min_leg_probability"] for x in t["legs"]))
        keys=[x["event_key"] for t in ledger.values() for x in t["legs"]]
        self.assertEqual(len(keys),len(set(keys)))
    def test_legacy_partial_behavior_preserved_for_replay(self):
        cards=tickets.compose([self.leg(1,.8),self.leg(2,.8)],"d",{},"standard",[("legacy","Legacy",.8,.85,3)],"now")
        self.assertEqual(len(cards[0]["legs"]),2)
    def test_bin_source_and_live_priority(self):
        ev={"historical_confidence_bins":{"yes:8":{"n":40,"wins":34}},"historical_bin_sources":{"yes:8":"Europe"}}
        self.assertEqual(evidence.qualify(ev,"yes",.82)["source"],"Europe")
        ev["confidence_bins"]={"yes:8":{"n":25,"wins":1}}
        self.assertIsNone(evidence.qualify(ev,"yes",.82))
    def test_lower_tier_can_mix_individual_confidences(self):
        rows=[self.leg(1,.9),self.leg(2,.7)]
        ledger={}
        tickets.compose(rows,"d",ledger,"standard",tickets.POLICIES["standard"],"now")
        self.assertEqual(list(ledger.values())[0]["tier"],"balanced")
        self.assertAlmostEqual(list(ledger.values())[0]["joint_estimate"],.63)
    def test_special_ticket_publication_gate(self):
        from unittest.mock import patch
        a=self.leg(1,.4);b=self.leg(2,.4)
        for x in (a,b):x["outcome_id"]="result:home+btts:yes"
        with patch.object(builder,"candidates",return_value=[a,b]):
            for failed in ({"n":26,"observed":.04,"mean_estimate":.13},{"n":100,"observed":.01,"mean_estimate":.15}):
                self.assertFalse(builder.select_btts_win([],"d",{},set(),"now",failed)[0]["legs"])
            self.assertTrue(builder.select_btts_win([],"d",{},set(),"now",{"n":50,"observed":.16,"mean_estimate":.15})[0]["legs"])
    def test_early_next_day_forecast_window(self):
        day=dt.date(2026,12,31)
        e={"start":"2026-12-31T23:15:00+00:00","status":"scheduled"}
        self.assertTrue(feed.forecast_window(e,day,dt.datetime(2026,12,31,18,0,tzinfo=feed.TZ)))
        self.assertFalse(feed.forecast_window(e,day,dt.datetime(2026,12,31,12,0,tzinfo=feed.TZ)))
        e["start"]="2027-01-01T05:00:00+00:00"
        self.assertFalse(feed.forecast_window(e,day,dt.datetime(2026,12,31,18,0,tzinfo=feed.TZ)))
