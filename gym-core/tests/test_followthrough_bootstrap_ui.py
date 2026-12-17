"""The real saved-run renderer accepts an unavailable bootstrap Sharpe interval."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest


def test_saved_run_panel_displays_unavailable_bootstrap_without_losing_return_interval():
    node=shutil.which("node")
    if node is None:
        pytest.skip("Node is required for the production JavaScript renderer contract")
    source=Path(__file__).parents[1]/"src/gym/ui/runs.js"
    program=r'''
const fs=require('fs'),vm=require('vm');
const source=fs.readFileSync(process.argv[1],'utf8');
const payload=JSON.parse(fs.readFileSync(0,'utf8'));
const shown=x=>x==null?'missing':String(x);
const context={input:payload,t:x=>x,esc:shown,ratio:shown,percent:shown,num:shown,rounded:x=>x,
  money:shown,code:shown,digits:shown,amount:shown,signed:()=>'',list:x=>Array.isArray(x)?x:[],
  stampHtml:shown,stat:(a,b,c)=>[a,b,c].join('|'),keyValues:x=>JSON.stringify(x),table:()=>''};
process.stdout.write(vm.runInNewContext(source+'\nperformancePanel(input,"USDT")',context));
'''
    data={"status":"AVAILABLE","returns":{"bootstrap_90":{"sharpe_per_period":None,
        "probability_sharpe_positive":None,"total_return":[-.1,.2],"sharpe_status":"UNAVAILABLE_DEGENERATE_RESAMPLES",
        "defined_sharpe_draws":499,"undefined_sharpe_draws":1}}}
    result=subprocess.run([node,"-e",program,str(source)],input=json.dumps(data),encoding="utf-8",capture_output=True,check=True)
    assert '["sharpeRange","unavailable"]' in result.stdout
    assert '["returnRange","-0.1 … 0.2"]' in result.stdout
    assert "psrBlock" not in result.stdout
    data["returns"]["bootstrap_90"].update(sharpe_per_period=[0,0],probability_sharpe_positive=0)
    result=subprocess.run([node,"-e",program,str(source)],input=json.dumps(data),encoding="utf-8",capture_output=True,check=True)
    assert '["sharpeRange","0 … 0"]' in result.stdout and "psrBlock: 0" in result.stdout
