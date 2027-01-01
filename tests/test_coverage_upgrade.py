import unittest, datetime as dt
from engine import deep_history,edition,tickets,feed,release_check
class CoverageUpgrade(unittest.TestCase):
    def event(self,**kw):
        return dict({'id':'1','league':'eng.2','sport':'football','home':'Millwall','away':'Wolverhampton Wanderers','home_id':'10','away_id':'11','start':'2027-01-01T12:30:00+00:00','status':'scheduled','home_score':None,'away_score':None},**kw)
    def test_actual_h2h_regression(self):
        rows=deep_history.load()
        m=deep_history.supplement(self.event(),[],rows,'2027-01-01T00:00:00+00:00')
        self.assertEqual(len(m['h2h']),5)
        self.assertEqual(m['h2h'][-1]['date'],'2026-12-12')
        self.assertEqual((m['h2h'][-1]['home_score'],m['h2h'][-1]['away_score']),(1,1))
        self.assertTrue(all(x['source_url'] for x in m['h2h']))
    def test_date_only_cutoff_and_cross_division(self):
        a={'match_date':'2026-12-29','league':'eng.1','home':'Millwall FC','away':'Wolves','home_score':0,'away_score':1}
        future={**a,'match_date':'2027-01-01'}
        conflicting={**a,'home_score':4}
        m=deep_history.supplement(self.event(),[],[a,future],'2027-01-01T10:00:00+00:00')
        self.assertEqual(len(m['h2h']),1)
        self.assertFalse(deep_history.supplement(self.event(),[],[a,conflicting],'2027-01-01T10:00:00+00:00')['h2h'])
    def test_all_statuses_and_late_fixture_keep(self):
        e=self.event()
        final=self.event(id='2',home='B',away='C',status='final',home_score=1,away_score=1)
        live=self.event(id='3',home='D',away='E',status='live')
        # Separate IDs and team IDs in different provider fixtures.
        final.update(home_id='12',away_id='13');live.update(home_id='14',away_id='15')
        old={'date':'2027-01-01','unavailable':[e]}
        rows=edition.explorer('2027-01-01',[],[],[final,live],old,'2027-01-01T15:00:00+00:00')
        self.assertEqual({x['status'] for x in rows},{'scheduled','live','final'})
        self.assertEqual(len(edition.explorer('2027-01-01',[e],[],[final,live],old,'2027-01-01T15:00:00+00:00')),2)
    def test_ticket_floor_does_not_remove_evidence(self):
        self.assertEqual(tickets.POLICIES['standard'][0][2],.65)
        self.assertEqual(tickets.POLICIES['standard'][2][2],.40)
        self.assertEqual(tickets.POLICIES['standard'][0][-1],.75)
if __name__=='__main__':unittest.main()
