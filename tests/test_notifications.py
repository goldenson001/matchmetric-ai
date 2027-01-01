import datetime as dt,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from engine import notifications as n,feed

NOW="2027-01-01T14:00:00+00:00"
ISSUE="2027-01-01T13:00:00+00:00"
START="2027-01-01T16:00:00+00:00"
def report():return {"date":"2027-01-01","generated_at":NOW,"edition_generated_at":ISSUE,"matches":[{}],"status":"partial"}
def ticket():return {"generated_at":ISSUE,"date":"2027-01-01","label":"Balanced","status":"pending","joint_estimate":.55,"legs":[{"start":START},{"start":START}]}

class NotificationTests(unittest.TestCase):
    def test_stable_ids_and_correction(self):
        tickets={"key":ticket()}
        row={"home":"A","away":"B","settled":{"home":1,"away":0,"settled_at":NOW}}
        one=n.build({},report(),{"r":row},tickets,NOW)
        self.assertEqual(len(one["events"]),3)
        two=n.build(one,report(),{"r":row},tickets,NOW)
        self.assertEqual(one,two)
        tickets["key"]["status"]="lost"
        later="2027-01-01T14:30:00+00:00"
        three=n.build(two,report(),{"r":row},tickets,later)
        self.assertEqual(sum(e["kind"]=="ticket_settled" for e in three["events"]),1)
        self.assertEqual(three,n.build(three,report(),{"r":row},tickets,later))
        tickets["key"]["status"]="pending"
        four=n.build(three,report(),{"r":row},tickets,later)
        self.assertEqual(sum(e["kind"]=="ticket_settled" for e in four["events"]),2)
    def test_disabled_no_send_and_expiry(self):
        events=n.build({},report(),{},{"key":ticket()},NOW)["events"]
        self.assertEqual(len(n.select_digest(events,{},NOW)),2)
        self.assertEqual(n.select_digest(events,{e["id"]:NOW for e in events},NOW),[])
        self.assertEqual(n.select_digest(events,{},"2027-01-01T17:00:01+00:00"),[])
        with tempfile.TemporaryDirectory() as td,patch.dict(os.environ,{"ENABLE_TELEGRAM":"false"}):
            self.assertEqual(n.telegram(Path(td),NOW,lambda *_:self.fail("Unexpected send")),"disabled")
    def test_fake_delivery_atomic_and_no_duplicate(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);(root/"site/data").mkdir(parents=True);(root/"state").mkdir()
            d=report();d["notifications"]=n.build({},d,{},{"key":ticket()},NOW)["events"]
            (root/"site/data/dashboard.json").write_text(json.dumps(d))
            sent=[]
            with patch.dict(os.environ,{"ENABLE_TELEGRAM":"true","TELEGRAM_BOT_TOKEN":"test-secret","TELEGRAM_CHAT_ID":"@test"}):
                self.assertEqual(n.telegram(root,NOW,lambda *_:False),"delivery failed")
                self.assertFalse((root/"state/telegram-delivery.json").exists())
                self.assertEqual(n.telegram(root,NOW,lambda *a:sent.append(a) or True),"sent")
                self.assertEqual(n.telegram(root,NOW,lambda *a:sent.append(a) or True),"no new updates")
                self.assertEqual(len(sent),1)
                raw=(root/"state/telegram-delivery.json").read_text()
                self.assertNotIn("test-secret",raw);self.assertNotIn("@test",raw)
    def test_malformed_provider_optional_data(self):
        league=("football","soccer","eng.2","Championship")
        comp={"date":START,"status":{"type":{"state":"pre"}},"competitors":[None,{"homeAway":"home","team":{"id":"1","name":"A"}},{"homeAway":"away","team":{"id":"2","name":"B"}}],"odds":[None,{"provider":"invalid","moneyline":[]}]}
        event={"id":"1","competitions":[comp],"links":[None]}
        self.assertIsNotNone(feed.parse_event(event,league))
        self.assertIsNone(feed.parse_event(None,league))
        self.assertIsNone(feed.parse_event({"competitions":[{"status":{"type":None},"competitors":[]}]},league))
    def test_exact_record_references_enrich_old_alerts(self):
        r={"home":"A","away":"B","start":START,"settled":{"home":1,"away":0,"settled_at":NOW}}
        one=n.build({},report(),{"r":r},{"ticket":ticket()},NOW)
        by_kind={e["kind"]:e for e in one["events"]}
        self.assertEqual(by_kind["match_final"]["record"],{"type":"match","key":"r","date":"2027-01-01"})
        self.assertEqual(by_kind["ticket_published"]["record"]["generated_at"],ISSUE)
        old={**one,"events":[{k:v for k,v in e.items() if k!="record"} for e in one["events"]]}
        self.assertEqual(n.build(old,report(),{"r":r},{"ticket":ticket()},NOW),one)
