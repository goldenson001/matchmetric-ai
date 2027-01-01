"""Synthetic test cases only. Test values are never published as sports fixtures."""
import unittest,datetime as dt
from engine import model,feed,run

def e(i,h='A',a='B',home=2,away=1,league='test',sport='football'):
    day=dt.datetime(2025,1,1,tzinfo=dt.timezone.utc)+dt.timedelta(days=i)
    return {"id":str(i),"start":day.isoformat(),"status":"final","league":league,"sport":sport,"home_id":h,"away_id":a,"home":h,"away":a,"home_score":home,"away_score":away}
class EngineTest(unittest.TestCase):
    def setUp(self):self.hist=[e(i,home=1+i%3,away=i%2) for i in range(60)]
    def test_probabilities(self):
        c,markets=model.predict(e(62),self.hist,model.PARAMS[0])
        self.assertGreater(len(markets),15)
        for m in markets:
            self.assertAlmostEqual(sum(o['p'] for o in m['outcomes']),1,places=4)
            self.assertTrue(all(0<=o['p']<=1 for o in m['outcomes']))
        scores=next(x for x in markets if x['id']=='correct_score')
        self.assertEqual(len(scores['outcomes']),37)
    def test_no_future_leak(self):
        base=model.predict(e(40),self.hist,model.PARAMS[0])
        modified=self.hist[:40]+[e(i,home=5,away=5) for i in range(40,60)]
        self.assertEqual(base,model.predict(e(40),modified,model.PARAMS[0]))
    def test_insufficient(self):
        self.assertIsNone(model.predict(e(3),self.hist[:2],model.PARAMS[0]))
    def test_btts_settlement(self):
        c,markets=model.predict(e(62),self.hist,model.PARAMS[0])
        for x in markets:
            self.assertIn(model.actual(x,2,1),[y['id'] for y in x['outcomes']])
        m=next(x for x in markets if x['id']=='btts')
        self.assertEqual(model.actual(m,1,0),'no')
        self.assertEqual(model.actual(m,2,1),'yes')
    def test_nonfootball(self):
        for sport,home,away in [('basketball',105,99),('hockey',4,2),('baseball',5,4),('american-football',27,17)]:
            hist=[e(i,home=home+i%5,away=away+i%4,sport=sport) for i in range(60)]
            c,markets=model.predict(e(62,home=home,away=away,sport=sport),hist,model.PARAMS[0])
            self.assertGreater(len(markets),4)
            for x in markets:
                self.assertAlmostEqual(sum(y['p'] for y in x['outcomes']),1,places=4)
                self.assertIn(model.actual(x,home,away),[y['id'] for y in x['outcomes']])
    def test_tune(self):
        best,rep=model.tune(self.hist)
        self.assertIn(best['test']['name'],[p['name'] for p in model.PARAMS])
        self.assertGreater(rep['test']['holdout'],0)
    def test_no_forced_parlay(self):
        cards=run.make_parlays([], "2026-01-01",{})
        self.assertTrue(all(not p['legs'] for p in cards))
    def test_settlement_identity(self):
        x=e(62);c,markets=model.predict(x,self.hist,model.PARAMS[0])
        ledger={model.event_key(x):{**x,'markets':markets}}
        run.settle(ledger,[{**x,'home_id':'X'}])
        self.assertNotIn('settled',ledger[model.event_key(x)])
        run.settle(ledger,[x])
        self.assertIn('settled',ledger[model.event_key(x)])
        out=run.performance(ledger,{})
        self.assertEqual(out['events_settled'],1)
        self.assertGreater(out['markets_settled'],0)
    def test_double_chance_truth_table_and_repair(self):
        x=e(62);_,markets=model.predict(x,self.hist,model.PARAMS[0]);r={**x,'markets':markets,'forecast_at':e(61)['start']}
        ledger={model.event_key(x):r};run.settle(ledger,[x]);frozen=r['settled'].copy()
        for h,a,expected in [(2,1,('yes','no','yes')),(0,0,('yes','yes','no')),(1,2,('no','yes','yes')),(2,2,('yes','yes','no'))]:
            self.assertEqual(tuple(model.actual({'id':'dc_'+k},h,a) for k in ('1X','X2','12')),expected)
        dc=next(m for m in markets if m['id']=='dc_12');dc['actual']='no';run.settle(ledger,[x]);self.assertEqual(dc['actual'],'yes');self.assertEqual(r['settled'],frozen)
    def test_stable_id_kickoff_revision(self):
        x=e(62);_,markets=model.predict(x,self.hist,model.PARAMS[0]);r={**x,'markets':markets,'forecast_at':e(61)['start']}
        ledger={model.event_key(x):r};actual={**x,'start':(dt.datetime.fromisoformat(x['start'])+dt.timedelta(hours=1)).isoformat()}
        run.settle(ledger,[actual]);self.assertEqual(r['settled']['result_start'],actual['start']);self.assertEqual(r['start'],x['start'])
        late={**x,'markets':markets,'forecast_at':(dt.datetime.fromisoformat(x['start'])-dt.timedelta(minutes=30)).isoformat()}
        earlier={**x,'start':(dt.datetime.fromisoformat(x['start'])-dt.timedelta(hours=1)).isoformat()}
        run.settle({model.event_key(x):late},[earlier]);self.assertNotIn('settled',late)
    def test_provider_rejects_bad_scores(self):
        self.assertIsNone(feed.parse_score(''))
        self.assertIsNone(feed.parse_score(None))
        self.assertIsNone(feed.parse_score('NaN'))
        self.assertEqual(feed.parse_score('0'),0)
        self.assertIsNone(feed.decimal('2.25'))
        self.assertAlmostEqual(feed.decimal('-150'),1.6667,places=4)
if __name__=="__main__":unittest.main()
