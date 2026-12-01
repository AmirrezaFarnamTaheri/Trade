"""Test drawdown and a two-issuer metals sleeve on disjoint calendar intervals."""
from datetime import timedelta
from unittest.mock import patch
from candle_study import OUT,ROOT,write
import gym.services.promoted_portfolio as e
db=e.open_readonly_market_db(ROOT/'data/live/market.db')
core=e.BASE_13_SYMBOLS
with e.readonly_snapshot(db):
    panel={s:e.load_keyed_candles(db,s,'1d') for s in (*core,'PAXGUSDT')}
db.close()
targets,_,_=e.build_frozen_slow_targets(panel)
data={s:{b.ts_start:b for b in v} for s,v in panel.items()}
bounds=['2025-07-01','2025-10-01','2026-01-01','2026-04-01','2026-07-01','2026-10-01','2026-11-01','2026-11-25']
rows=[]
for start,end in zip(bounds,bounds[1:]):
    dates=[t for t in sorted(targets) if start<=str(t.date())<end]
    for arm in ('baseline','trim_cash','single','split'):
        nav=[];stats=[0,0]
        class Observer(e.SelfFinancingLedger):
            def mark_nav(self,prices):
                v=super().mark_nav(prices)
                self.latest=float(v)
                return v
            def rebalance_to_targets(self,*args,**kwargs):
                result=super().rebalance_to_targets(*args,**kwargs)
                nav.append(float(self.mark_nav(args[2])))
                return result
            def __init__(self,*args,**kwargs):
                super().__init__(*args,**kwargs);book.append(self)
        book=[]
        def provide(t,w):
            raw=targets[t];mom={}
            for s,bars in data.items():
                pair=[bars.get(t-timedelta(days=n)) for n in (22,1)]
                if all(b and b.ts_avail<=t and b.clock_complete and b.close>0 for b in pair):
                    mom[s]=pair[1].close/pair[0].close-1
            observed=[mom[s] for s in core if s!='XAUTUSDT' and s in mom]
            now=book[0].latest
            weak=len(observed)>=10 and sum(v>0 for v in observed)<len(observed)/2
            peak=max([now]+nav[-10:])
            if arm=='baseline' or not (weak or now<.96*peak):return raw
            stats[0]+=1;stats[1]+=int(now<.96*peak)
            v={s:(x if s=='XAUTUSDT' else x*.75) for s,x in raw.items()}
            issuers=['XAUTUSDT'] if arm=='single' else ['XAUTUSDT','PAXGUSDT'] if arm=='split' else []
            head=min(.19,.30-v.get('XAUTUSDT',0),.95-sum(v.values()))
            for s in issuers:
                if mom.get(s,0)>0:v[s]=v.get(s,0)+max(0,head)/len(issuers)
            return v
        with patch.object(e,'BASE_13_SYMBOLS',(*core,'PAXGUSDT')),patch.object(e,'SelfFinancingLedger',Observer):
            r=e._simulate_reference_arm(panel,targets,dates,arm_name=arm,policy=e.SlowCorePolicy(),target_provider=provide)
        rows.append(dict(start=start,end_exclusive=end,arm=arm,active=stats[0],drawdown_triggers=stats[1],net=r['ret_pct'],dd=r['max_dd_pct'],fees=r['fees_usdt']))
write('carbon_metals.csv',rows)
