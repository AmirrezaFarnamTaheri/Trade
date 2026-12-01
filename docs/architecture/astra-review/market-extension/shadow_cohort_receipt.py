from pathlib import Path
import subprocess,json,sys
from datetime import UTC,datetime
from candle_study import ROOT,OUT
from gym.services.shadow_portfolio_journal import JOURNAL,score
root=ROOT/"data/live"
service=subprocess.run(["sc.exe","query","TradingGYMExecutor"],capture_output=True,text=True,check=True)
if "STOPPED" not in service.stdout:raise RuntimeError(service.stdout)
task=subprocess.run(["powershell","-NoProfile","-Command","Get-ScheduledTaskInfo -TaskName TradingGYM-ReferencePortfolio-Shadow | Select LastTaskResult,NextRunTime | ConvertTo-Json"],capture_output=True,check=True,text=True)
record=json.loads((root/JOURNAL).read_text().splitlines()[0])
receipt=dict(observed_at=datetime.now(UTC).isoformat(),windows_service="STOPPED",task=json.loads(task.stdout),
             enrollment=record,score=score(root))
(OUT/"shadow_cohort_launch.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf8",newline="\n")
