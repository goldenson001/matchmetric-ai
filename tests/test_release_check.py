import datetime as dt,copy,unittest
from engine import release_check,model
from engine.identity import moment
from test_engine import e
class ReleaseCheck(unittest.TestCase):
    def test_three_separate_time_ordered_partitions(self):
        history=[e(i) for i in range(250)]
        train,qual=model.split_time(history);fit,prom=model.development_split(train)
        self.assertTrue(fit and prom and qual)
        self.assertGreaterEqual(moment(prom[0]['start'])-moment(fit[-1]['start']),dt.timedelta(hours=6))
        self.assertGreaterEqual(moment(qual[0]['start'])-moment(prom[-1]['start']),dt.timedelta(hours=6))
        self.assertEqual(len({x['id'] for x in fit+prom+qual}),len(fit+prom+qual))
    def test_power_no_evidence(self):
        self.assertEqual(model.select_power([],[])[0],1)
    def test_gate_checks_probability_and_frozen_record(self):
        row={**e(10),'key':'test:10','forecast_at':e(9)['start'],'markets':[model.market('result','Result',[('home','Home',.6),('away','Away',.4)])]}
        ledger={row['key']:row};d={'date':'x','matches':[row]}
        self.assertFalse(release_check.errors(ledger,{},d))
        invalid=copy.deepcopy(row);invalid['markets'][0]['outcomes'][0]['p']=.9
        self.assertTrue(release_check.errors({row['key']:invalid},{},d))
        self.assertTrue(release_check.errors(ledger,{},d,{'date':'x','matches':[invalid]}))
    def test_gate_detects_wrong_settlement(self):
        row={**e(10),'key':'test:10','forecast_at':e(9)['start'],'settled':{'home':2,'away':1},'markets':[model.market('dc_12','DC',[('yes','Yes',.6),('no','No',.4)])]}
        row['markets'][0]['actual']='no';self.assertTrue(release_check.errors({row['key']:row},{},{'matches':[row]}))
