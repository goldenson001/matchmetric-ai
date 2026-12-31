"""Regression cases for audited defects. Synthetic inputs are tests only."""
import datetime as dt
import unittest
from unittest.mock import patch
from engine import model, run, feed
from engine.identity import dedupe_finals, same_fixture, moment
from test_engine import e

class AuditTests(unittest.TestCase):
    def test_duplicates_and_conflicts(self):
        x=e(1,league='nhl',sport='hockey')
        y={**x,'id':'other','league':'nhl:league'}
        result,report=dedupe_finals([x,y])
        self.assertEqual(len(result),1)
        self.assertEqual(report['duplicate_results'],1)
        self.assertEqual(result[0]['league'],'nhl:league')
        result,report=dedupe_finals([x,{**y,'home_score':4}])
        self.assertFalse(result)
        self.assertEqual(report['conflicting_results'],2)
    def test_competitions_are_distinct(self):
        self.assertFalse(same_fixture(e(1,league='mens-college-basketball'),e(1,league='womens-college-basketball')))
        with self.assertRaises(ValueError):moment('2025-01-01T10:00:00')
    def test_split_group_and_purge(self):
        rows=[{**e(i//5),'id':str(i)} for i in range(100)]
        train,test=model.split_time(rows)
        self.assertTrue(train and test)
        self.assertGreaterEqual(moment(test[0]['start'])-moment(train[-1]['start']),dt.timedelta(hours=6))
        self.assertFalse(set(x['start'] for x in train)&set(x['start'] for x in test))
    def test_real_forecast_cutoff(self):
        past=[e(i) for i in range(55)]
        cutoff=e(40)['start']
        self.assertEqual(model.predict(e(56),past,model.PARAMS[0],as_of=cutoff),
                         model.predict(e(56),past[:40],model.PARAMS[0],as_of=cutoff))
    def test_invalid_finals(self):
        self.assertFalse(model.valid(e(1,home=True)))
        self.assertFalse(model.valid(e(1,home=1,away=1,sport='hockey')))
        self.assertFalse(model.valid(e(1,home=-1)))
        self.assertFalse(feed.safe_url('https://www.espn.com.evil.example/a',{'www.espn.com'}))
    def test_alias_settlement_and_correction(self):
        x=e(62,league='nhl',sport='hockey')
        r={**x,'forecast_at':e(61)['start'],'markets':[model.market('result','Result',[('home','Home',.8),('away','Away',.2)])]}
        ledger={model.event_key(x):r}; y={**x,'id':'different','league':'nhl:league'}
        run.settle(ledger,[y]);self.assertEqual(r['settled']['home'],2)
        run.settle(ledger,[{**y,'home_score':3}]);self.assertEqual(r['settled']['home'],3)
        self.assertEqual(len(r['settlement_corrections']),1)
    def test_parlay_gates(self):
        now='2026-01-01T10:00:00+00:00'
        def row(i,h,a):
            x={**e(i,h,a),'start':'2026-01-01T15:00:00+00:00','league_name':'Test','key':str(i)}
            return {**x,'context':{'home_matches':10,'away_matches':10},'validation':{'holdout_events':40,'markets':{'result':{'n':40,'confidence_bins':{'home:9':{'n':40,'wins':38}}}}},'markets':[model.market('result','Result',[('home','Home',.9),('draw','Draw',.05),('away','Away',.05)])]}
        r=[row(1,'A','B'),row(2,'A','C'),row(3,'D','E')]
        with patch.object(run,'now_iso',return_value=now):
            self.assertFalse(run.make_parlays(r,'2026-01-01',{},set())[0]['legs'])
            card=run.make_parlays(r,'2026-01-01',{}, {'1','2','3'})[0]
            self.assertEqual([x['event_key'] for x in card['legs']],['1','3'])
            self.assertAlmostEqual(card['joint_estimate'],.81)
            self.assertAlmostEqual(card['dependence_lower_bound'],.8)
            self.assertAlmostEqual(card['dependence_upper_bound'],.9)
            r[2]['validation']['markets']={}
            self.assertFalse(run.make_parlays(r,'2026-01-01',{}, {'1','2','3'})[0]['legs'])
    def test_fallback_keeps_unmatched_primary_fixture(self):
        x={**e(1,league='nhl',sport='hockey'),'status':'scheduled','quote':{'provider':'test'}}
        y={**e(2,league='nhl',sport='hockey'),'status':'scheduled'}
        alias={**x,'id':'alias','league':'nhl:league','quote':None}
        merged=feed.merge_schedule({model.event_key(x):x,model.event_key(y):y},'nhl',[alias])
        self.assertIn(model.event_key(y),merged)
        self.assertNotIn(model.event_key(x),merged)
        self.assertEqual(merged[model.event_key(alias)]['quote'],x['quote'])
    def test_losing_leg_settles_ticket(self):
        ledger={'a':{'sport':'football','settled':{},'markets':[{'id':'result','actual':'away'}]}}
        tickets={'x':{'legs':[{'event_key':'a','market_id':'result','outcome_id':'home'},{'event_key':'b','market_id':'result','outcome_id':'home'}]}}
        run.performance(ledger,tickets)
        self.assertEqual(tickets['x']['status'],'lost')
