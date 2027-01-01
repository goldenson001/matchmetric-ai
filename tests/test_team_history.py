import datetime as dt
import unittest
from engine import team_history as t, model

class TeamSchedule(unittest.TestCase):
    def event(self,score=103,status='post',complete=True):
        return {'id':'123','date':'2024-01-02T18:00:00Z','competitions':[{'date':'2024-01-02T18:00:00Z','status':{'type':{'completed':complete,'state':status,'name':'STATUS_FINAL'}},'competitors':[{'homeAway':'home','team':{'id':'23','displayName':'Sacramento Kings'},'score':{'value':score,'displayValue':str(score)}},{'homeAway':'away','team':{'id':'17','displayName':'Brooklyn Nets'},'score':{'value':99,'displayValue':'99'}}]}]}
    def test_exact_team_and_final(self):
        job=('espn','basketball','nba','23','2024')
        rows=t.parse_espn({'events':[self.event(),self.event(status='pre',complete=False)]},job)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['home_score'],103)
        self.assertEqual(t.parse_espn({'events':[self.event()]},('espn','basketball','nba','99','2024')),[])
        self.assertIsNone(t.schedule_score({'value':10,'displayValue':'11'}))
    def test_cutoff_provenance(self):
        rows=t.parse_espn({'events':[self.event()]},('espn','basketball','nba','23','2024'))
        fixture={**rows[0],'start':'2024-01-03T18:00:00Z','status':'scheduled'}
        self.assertEqual(len(model.display_form(fixture,rows,fixture['start'])['h2h']),1)
        self.assertEqual(model.display_form(fixture,rows,'2024-01-02T19:00:00Z')['h2h'],[])
        self.assertIn('source_url',model.display_form(fixture,rows,fixture['start'])['h2h'][0])
    def test_jobs_for_deficit(self):
        m={'league':'nba','source':'ESPN public scoreboard','home_id':'23','away_id':'17','display_history':{'home_form':[1]*5,'away_form':[],'h2h':[]}}
        jobs=t.jobs_for([m],dt.datetime(2027,1,1,tzinfo=dt.timezone.utc))
        self.assertEqual(jobs[0][3],'17')
        self.assertEqual(jobs[0][-1],'now')
        self.assertIn(('espn','basketball','nba','23','2025'),jobs)
    def test_discovered_football_history(self):
        from engine.deep_history import supplement
        base={'sport':'football','league':'espn:all','id':'a','home':'Newcastle Jets','away':'Wellington Phoenix','home_id':'1','away_id':'2','status':'final','home_score':2,'away_score':1,'start':'2024-01-01T10:00:00Z'}
        game={**base,'id':'b','start':'2024-03-01T10:00:00Z','status':'scheduled'}
        self.assertEqual(len(supplement(game,[base],[],game['start'])['h2h']),1)
    def test_conflicting_daily_observations(self):
        rows=t.parse_espn({'events':[self.event()]},('espn','basketball','nba','23','2024'))
        a=rows[0];b={**a,'id':'124','start':'2024-01-02T20:00:00+00:00'}
        fixture={**a,'start':'2024-01-03T18:00:00+00:00','status':'scheduled'}
        self.assertEqual(len(model.display_form(fixture,[a,b],fixture['start'])['home_form']),1)
        self.assertEqual(model.display_form(fixture,[a,{**b,'home_score':104}],fixture['start'])['h2h'],[])
