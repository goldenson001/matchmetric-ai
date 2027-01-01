import copy,unittest
from engine import live_research as l,telegram_check as t

class LiveResearchTests(unittest.TestCase):
    def row(self):
        return {"sport":"football","start":"2027-01-01T14:00:00Z","forecast_at":"2027-01-01T13:00:00Z",
                 "context":{"home_mu":1.6,"away_mu":1.0},"markets":[{"id":"result","outcomes":[{"id":"home","p":.5},{"id":"draw","p":.25},{"id":"away","p":.25}]}]}
    def sample(self):
        return {"source":"ESPN public scoreboard","detail":"HT","home":1,"away":0,"observed_at":"2027-01-01T14:50:00Z"}
    def test_distribution_and_research_gate(self):
        r=self.row();s=self.sample();p=l.forecast(r,s)
        self.assertAlmostEqual(sum(p["result"].values()),1)
        self.assertGreater(p["result"]["home"],p["result"]["away"])
        self.assertIsNone(p["market_prices"]);self.assertTrue(p["research_only"])
        self.assertEqual(l.evaluate({"a":r})["alert_status"],"research_only")
    def test_no_inferred_halftime_or_backfill(self):
        r=self.row();s=self.sample()
        for bad in [{"detail":"45'"},{"detail":"Full Time"},{"observed_at":"2027-01-01T15:40:00Z"},{"home":None},{"source":"unverified"}]:
            self.assertIsNone(l.forecast(r,{**s,**bad}))
        r["live_observations"]=[s]
        l.capture({"r":r},"2027-01-01T14:51:00Z")
        self.assertNotIn("halftime_shadow",r)
        l.capture({"r":r},s["observed_at"]);p=copy.deepcopy(r["halftime_shadow"])
        r["live_observations"].append({**s,"home":2,"observed_at":"2027-01-01T14:51:00Z"})
        l.capture({"r":r},"2027-01-01T14:51:00Z")
        self.assertEqual(r["halftime_shadow"],p)
        r["settled"]={"home":2,"away":0,"settled_at":"2027-01-01T16:00:00Z"}
        self.assertEqual(l.evaluate({"r":r})["settled"],1)
        r["settled"]["home"]=0
        self.assertEqual(l.evaluate({"r":r})["inconsistent"],1)
    def test_destination_checks_and_explicit_send(self):
        def read(token,method,payload):
            if method=="getMe":return {"id":123,"is_bot":True,"username":"DeMetricsbot"}
            if method=="getChat":return {"id":456,"type":"private"}
        self.assertIn("itself",t.check("123:abc","@DeMetricsbot",read))
        self.assertIn("private chat accessible",t.check("123:abc","456",read))
        sent=[]
        self.assertEqual(t.delivery_test("123:abc","456",read,lambda *a:sent.append(a) or True),"test message delivered")
        self.assertEqual(len(sent),1)
        self.assertNotEqual(t.delivery_test("123:abc","123",read,lambda *a:self.fail("wrong destination")),"test message delivered")
    def test_self_identification_explicit_and_private(self):
        def update(cid,content="/matchmetric_chatid",kind="private",at=2999):
            return {"message":{"text":content,"date":at,"chat":{"type":kind,"id":cid},"from":{"id":cid,"is_bot":False}}}
        sent=[]
        reader=lambda *_:[update(456),update(789,"hello"),update(812,kind="group"),update(999,at=0)]
        self.assertIn("delivered",t.reply_chat_id("123:abc",reader,lambda *a:sent.append(a) or True,now=3000))
        self.assertEqual(len(sent),1)
        self.assertEqual(sent[0][1],"456")
        self.assertNotIn("delivered",t.reply_chat_id("123:abc",lambda *_:[update(456),update(789)],lambda *_:self.fail("ambiguous request"),now=3000))
