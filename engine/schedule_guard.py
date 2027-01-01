"""Skip only redundant midnight recovery jobs; do not skip regular refreshes."""
import datetime as dt
import json
import os
from pathlib import Path
from .feed import TZ
from .identity import moment

RECOVERY={"23,49 0 * * *"}

def should_run(snapshot,now,event,schedule):
    if event!="schedule" or schedule not in RECOVERY:return True
    today=moment(now).astimezone(TZ).date().isoformat()
    return not (snapshot.get("date")==today and snapshot.get("status") in ("ready","partial") and bool(snapshot.get("matches")))

def main():
    path=Path(__file__).resolve().parents[1]/"site/data/dashboard.json"
    try:snapshot=json.loads(path.read_text())
    except (OSError,ValueError):snapshot={}
    run=should_run(snapshot,dt.datetime.now(dt.timezone.utc).isoformat(),os.getenv("EVENT_NAME"),os.getenv("EVENT_SCHEDULE"))
    with open(os.environ["GITHUB_OUTPUT"],"a") as f:f.write("run="+str(run).lower()+"\n")
    print("Forecast required" if run else "Edition already published; recovery run skipped")
if __name__=="__main__":main()
