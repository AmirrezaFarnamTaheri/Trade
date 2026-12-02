import csv,random,statistics as st
from pathlib import Path
from collections import defaultdict
p=Path(__file__).resolve().parent
rows=list(csv.DictReader((p/'decision_trace.csv').open()));dates=sorted({r['date'] for r in rows});groups=defaultdict(list)
for r in rows:groups[r['date']].append(r)
out=[]
for action in ['band_blocks_entry','enter','add','exit']:
 for h in [3,7,14]:
  for delay in [0,1]:
   for fee in [16,40]:
    results=[]
    for seed in range(51):
     rng=random.Random(seed);cash=1000.;busy=-1;count=0;quarters=defaultdict(float);peak=cash;dd=0
     for i,date in enumerate(dates):
      if i<busy or i+h>=len(dates):continue
      pool=[r for r in groups[date] if r['action']==action]
      if not pool:continue
      pick=max(pool,key=lambda r:(float(r['raw_target']),r['symbol']))
      if seed:
       peers=[r for r in groups[date] if r['eligible']=='1' and r['symbol']!=pick['symbol']]
       pick=rng.choice(peers)
      gain=(1+float(pick[f'next_{h}d_pct'])/100)/(1+(float(pick['next_1d_pct'])/100 if delay else 0))
      pnl=.25*cash*(gain*(1-fee/10000)/(1+fee/10000)-1)
      cash+=pnl;peak=max(peak,cash);dd=max(dd,1-cash/peak);quarters[date[:4]+'Q'+str((int(date[5:7])-1)//3+1)]+=pnl;count+=1;busy=i+h
     results.append((cash/10-100,count,dd*100,quarters))
    ret,n,dd,q=results[0];sham=[v[0] for v in results[1:]]
    out.append(dict(action=action,horizon=h,delay=delay,fee_bp=fee,trades=n,net_pct=ret,realized_dd_pct=dd,median_placebo=st.median(sham),placebos_beaten=sum(ret>x for x in sham),positive_entry_quarters=sum(x>0 for x in q.values()),pnl_without_best_quarter=sum(q.values())-max(q.values(),default=0)))
with (p/'single_slot_counterfactuals.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(out[0]));w.writeheader();w.writerows(out)
for r in out:
 if r['action']=='band_blocks_entry' and r['fee_bp']==16:print(r)
