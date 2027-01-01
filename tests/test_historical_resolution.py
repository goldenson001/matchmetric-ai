import unittest
from engine import deep_history as d,history_review as review
class Resolution(unittest.TestCase):
    def fixture(self,h,a,league='eng.4',sport='football'):
        return {'key':'a','home':h,'away':a,'league':league,'sport':sport,'start':'2027-01-01T15:00:00+00:00','home_id':'1','away_id':'2','markets':[{'id':'result'}]}
    def test_colchester_prior_divisions(self):
        e=self.fixture('Colchester United','Rotherham United')
        out=d.supplement(e,[],d.load(),e['start'])
        self.assertEqual(len(out['h2h']),5)
        self.assertGreaterEqual(len(out['h2h_all']),25)
        self.assertEqual(out['h2h'][-1]['date'],'2014-03-04')
        self.assertTrue(all(x['date']<'2027-01-01' for x in out['h2h_all']))
        self.assertIn('2003-09-23',[x['date'] for x in out['h2h_all']])
    def test_first_meeting(self):
        e=self.fixture('Gonzaga Bulldogs','Cornell Big Red','mens-college-basketball','basketball')
        out=d.supplement(e,[],d.load(),e['start'])
        self.assertEqual(out['h2h_status'],'first_meeting')
        self.assertFalse(out['h2h'])
    def test_official_basketball_score(self):
        e=self.fixture('Princeton Tigers','Oregon State Beavers','womens-college-basketball','basketball')
        out=d.supplement(e,[],d.load(),e['start'])
        self.assertEqual(out['h2h'][0]['home_score'],69)
    def test_gate_and_reverse_venue(self):
        e=self.fixture('Colchester United','Rotherham United')
        e['display_history']={'home_form':[{}]*5,'away_form':[{}]*5,'h2h':[{'date':'2026-01-01','home':'Rotherham United','away':'Colchester United','home_score':1,'away_score':2}]}
        leg={'event_key':'a','market_id':'result','outcome_id':'home'}
        r=review.review(e,leg)
        self.assertTrue(r['eligible']);self.assertEqual(r['recent_h2h_hits'],1)
        e['display_history']['h2h']=[]
        self.assertFalse(review.review(e,leg)['eligible'])
        e['display_history']['h2h_status']='first_meeting'
        self.assertTrue(review.review(e,leg)['eligible'])
    def test_old_archive_filename(self):
        self.assertTrue(d.url('2000-01',3).endswith('3-division2.json'))
