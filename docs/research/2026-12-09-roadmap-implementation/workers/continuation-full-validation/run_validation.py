"""One pinned full-suite execution with distinct STARTED/result receipts."""
import argparse
import shutil
import concurrent.futures
import hashlib
import importlib.metadata
import json
import os
import pathlib
import platform
import re
import subprocess
import sys
import threading
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

parser = argparse.ArgumentParser(description="Pin a checkout and retain every full validation attempt without overwrite")
parser.add_argument("--checkout", required=True, type=pathlib.Path)
parser.add_argument("--source", required=True)
parser.add_argument("--receipts", required=True, type=pathlib.Path)
parser.add_argument("--logs", required=True, type=pathlib.Path)
args = parser.parse_args()
ROOT = args.checkout.resolve()
CWD = ROOT / "gym-core"
OUT = args.receipts.resolve()
LOGS = args.logs.resolve()
PY = pathlib.Path(sys.executable)
PIN = args.source
if not re.fullmatch(r"[0-9a-f]{40}", PIN):
 raise ValueError("a full 40-character pinned source commit is required")
LOCK=threading.Lock()

def git(*args):
 return subprocess.check_output(['git',*args],cwd=ROOT,text=True).strip()
def utc():return datetime.now(timezone.utc).isoformat()
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def save(path,data):
 path.write_text(json.dumps(data,indent=2,sort_keys=True)+'\n')
def update(key,result):
 with LOCK:
  checkpoint=json.loads((OUT/'checkpoint.json').read_text())
  checkpoint['attempts'][key]=result
  checkpoint['last_updated_at_utc']=utc()
  save(OUT/'checkpoint.json',checkpoint)
def test_counts(path, log):
 if not path.exists():return None
 root=ET.parse(path).getroot()
 suites=[root] if root.tag=='testsuite' else list(root.iter('testsuite'))
 totals={key:sum(int(s.attrib.get(key,0)) for s in suites) for key in ('tests','failures','errors','skipped')}
 totals['passed']=totals['tests']-totals['failures']-totals['errors']-totals['skipped']
 skips={}
 for node in root.iter('testcase'):
  item=node.find('skipped')
  if item is not None:
   reason=item.attrib.get('message','UNKNOWN')
   skips[reason]=skips.get(reason,0)+1
 totals['skip_reasons']=skips
 totals['junit_passed_entries']=totals.pop('passed')
 summaries=[line for line in log.read_text().splitlines() if re.match(r"^\d+ passed(?:,| in )",line)]
 summary=summaries[-1] if summaries else None
 totals['console_summary']=summary
 totals['primary_test_cases_passed']=int(summary.split()[0]) if summary else None
 match=re.search(r"(?:^|,\s*)(\d+) subtests passed",summary or "")
 totals['subtests_passed']=int(match.group(1)) if match else 0
 if totals['primary_test_cases_passed'] is not None:
  totals['count_identity_matches']=totals['primary_test_cases_passed']+totals['subtests_passed']==totals['junit_passed_entries']
 return totals

def run(key,argv,profile='default'):
 env=os.environ.copy();env['PYTHONPATH']=str(CWD/'src')
 env['COVERAGE_FILE']=str(LOGS/(profile+'.coverage'))
 env['TMPDIR']=str(LOGS/('runtime-'+profile));pathlib.Path(env['TMPDIR']).mkdir(exist_ok=True)
 if profile=='kernel':env['GYM_RUST_KERNEL']='1'
 else:env.pop('GYM_RUST_KERNEL',None)
 log=LOGS/(key+'.log')
 receipt={'attempt_id':key,'status':'STARTED','source_head':git('rev-parse','HEAD'),'source_tree':git('rev-parse','HEAD^{tree}'),'cwd':str(CWD),'command':list(map(str,argv)),'started_at_utc':utc(),'profile':profile,'environment':{k:env.get(k) for k in ('PYTHONPATH','GYM_RUST_KERNEL','COVERAGE_FILE','TMPDIR')},'log_path':str(log),'exit_code':None}
 assert receipt['source_head']==PIN
 save(OUT/(key+'-started.json'),receipt);update(key,receipt)
 started=time.monotonic()
 with log.open('wb') as stream:
  result=subprocess.run(list(map(str,argv)),cwd=CWD,env=env,stdout=stream,stderr=subprocess.STDOUT)
 receipt.update(status='PASSED' if result.returncode==0 else 'FAILED',exit_code=result.returncode,finished_at_utc=utc(),elapsed_seconds=round(time.monotonic()-started,3),log_sha256=sha(log),log_bytes=log.stat().st_size)
 xml=LOGS/(profile+'.junit.xml')
 if key in ('python-default','python-kernel'):
  receipt['tests']=test_counts(xml,log)
  if xml.exists():receipt['junit_sha256']=sha(xml)
 receipt['head_unchanged']=git('rev-parse','HEAD')==PIN
 save(OUT/(key+'-result.json'),receipt);update(key,receipt)
 print(json.dumps({'attempt':key,'status':receipt['status'],'exit_code':result.returncode,'tests':receipt.get('tests'),'log':str(log)}),flush=True)
 return receipt

def default():
 results=[run('python-default',[PY,'-m','coverage','run','--source=src/gym','-m','pytest','-q','-ra','--basetemp='+str(LOGS/'pytest-default'),'--junitxml='+str(LOGS/'default.junit.xml')])]
 results.append(run('coverage-json',[PY,'-m','coverage','json','-o',LOGS/'coverage.json']))
 for key,options in (
  ('coverage-domain',['--include=src/gym/domain/*','--precision=2','--fail-under=93']),
  ('coverage-core',['--format=total','--fail-under=86']),
  ('coverage-forward',['--include=src/gym/services/forward/champion_forward_journal.py,src/gym/services/forward/champion_forward_scorer.py,src/gym/services/forward/champion_v2_journal.py,src/gym/services/forward/operational_health.py,src/gym/services/forward/gru_engine.py','--format=total','--fail-under=50'])):
  results.append(run(key,[PY,'-m','coverage','report',*options]))
 return results

def kernel():
 return [run('python-kernel',[PY,'-m','pytest','-q','-ra','--basetemp='+str(LOGS/'pytest-kernel'),'--junitxml='+str(LOGS/'kernel.junit.xml')],profile='kernel')]

def static():
 ruff=PY.with_name('ruff')
 return [run('ruff',[ruff,'check','src','tests']),run('complexity-core',[ruff,'check','--isolated','--select','C901','--config','lint.mccabe.max-complexity=20','src/gym/domain/sim.py']),run('complexity-ratchet',[PY,'scripts/complexity_ratchet.py'])]

assert git('rev-parse','HEAD')==PIN
assert not git('status','--porcelain','--','gym-core','executor','contracts','.github')
assert not OUT.exists() and not LOGS.exists(), 'preserve prior runs; choose new receipt and log directories'
assert shutil.disk_usage(ROOT).free >= 5 * 1024**3, 'retain the existing 5 GiB runtime free-space safety floor'
OUT.mkdir(parents=True);LOGS.mkdir(parents=True)
versions={}
for name in ('pytest','coverage','ruff','exec-kernel','numpy','scipy','cvxpy','skfolio','hypothesis'):
 try:versions[name]=importlib.metadata.version(name)
 except importlib.metadata.PackageNotFoundError:versions[name]=None
checkpoint={'schema':'full-validation-checkpoint/1','status':'STARTED','code_baseline':PIN,'code_tree':git('rev-parse','HEAD^{tree}'),'branch_at_execution':git('rev-parse','--abbrev-ref','HEAD'),'date':'2026-12-09','user_timezone':'Asia/Tehran','python':sys.version,'platform':platform.platform(),'dependencies':versions,'protocol':{'default':'Full pytest suite under coverage7.6.10','kernel':'Full pytest suite under GYM_RUST_KERNEL=1','isolated':['basetemp','TMPDIR','COVERAGE_FILE','logs','JUnit outputs'],'floors':{'domain':93,'core':86,'forward_listed':50},'floor_source':'.github/workflows/validate.yml','no_floor_changes':True,'on_failure':'Preserve original log and report to coordinator; no silent rerun'},'attempts':{},'last_updated_at_utc':utc(),'next_action':'Observe running attempts; unfinished STARTED is not completion.','host':'UNOBSERVED','financial_authority':False,'externally_authorized_human_review':False}
save(OUT/'checkpoint.json',checkpoint)
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
 futures=[executor.submit(fn) for fn in (default,kernel,static)]
 results=[]
 for future in concurrent.futures.as_completed(futures):results.extend(future.result())
with LOCK:
 checkpoint=json.loads((OUT/'checkpoint.json').read_text())
 checkpoint['status']='PASSED_SCOPED' if all(r['exit_code']==0 for r in results) else 'FAILED'
 checkpoint['source_paths_unchanged']=not bool(git('status','--porcelain','--','gym-core','executor','contracts','.github'))
 checkpoint['next_action']='Coordinator reviews failures or accepts scoped local validation; remote CI and host qualification remain separate.'
 checkpoint['last_updated_at_utc']=utc();save(OUT/'checkpoint.json',checkpoint)
print(json.dumps({'complete':checkpoint['status'],'attempt_count':len(results)}),flush=True)
sys.exit(0 if checkpoint['status']=='PASSED_SCOPED' else 1)
