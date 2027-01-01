import unittest
from engine import tickets,free_odds
NOW="2027-01-01T04:30:00+00:00"
def leg(i,p,odds,provider="Book A",time=NOW):
    return {"event_key":str(i),"home":"H"+str(i),"away":"A"+str(i),"sport":"football","outcome_id":"yes","p":p,"start":"2027-01-01T16:00:00+00:00",
            "qualification":{"wilson_lower":p-.1,"observed":p},"quote":{"provider":provider+" via The Odds API","observed_at":time,"decimal":odds} if odds else None}
class PricePolicy(unittest.TestCase):
    def test_exact_floor_and_provider(self):
        for odds,provider,time in [(1.3,"Book A",NOW),(1.6,"Book B",NOW),(1.6,"Book A","2027-01-01T00:00:00+00:00"),(None,"Book A",NOW)]:
            cards=tickets.compose([leg(1,.9,1.3),leg(2,.9,odds,provider,time)],"2027-01-01",{},"standard",tickets.POLICIES["standard"],NOW,minimum=2)
            self.assertFalse(any(c["legs"] for c in cards))
        a,b=leg(1,.90,1.25),leg(2,.90,1.60)
        cards=tickets.compose([a,b],"2027-01-01",{},"standard",tickets.POLICIES["standard"],NOW,minimum=2)
        self.assertEqual(cards[0]["quoted_combined_decimal"],2.0)
    def test_old_ledger_immutable_and_multi_provider(self):
        a,b=leg(1,.9,1.2),leg(2,.9,1.8,"Book B")
        a["quote_options"]=[leg(1,.9,1.3,"Book B")["quote"]]
        ledger={};old=tickets.compose([a,b],"2027-01-01",ledger,"standard",tickets.POLICIES["standard"],NOW)
        before=dict(ledger)
        cards=tickets.compose([a,b],"2027-01-01",ledger,"standard",tickets.POLICIES["standard"],NOW,minimum=2.0)
        self.assertGreaterEqual(cards[0]["quoted_combined_decimal"],2)
        self.assertTrue(all(ledger[k]==v for k,v in before.items()))
        self.assertEqual(len(ledger),len(before)+1)
    def test_refresh_limit(self):
        state={};self.assertTrue(free_odds.price_refresh_due(state,NOW));free_odds.mark_price_refresh(state,NOW)
        self.assertFalse(free_odds.price_refresh_due(state,NOW))
        later="2027-01-01T12:00:00+00:00";self.assertTrue(free_odds.price_refresh_due(state,later));free_odds.mark_price_refresh(state,later)
        self.assertFalse(free_odds.price_refresh_due(state,"2027-01-01T22:00:00+00:00"))
