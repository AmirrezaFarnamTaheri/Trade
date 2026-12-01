"""Matched-risk weekly signal selection using the promoted engine's decimal spot ledger."""
from decimal import Decimal
from datetime import date
from statistics import mean

import numpy as np
import gym.services.promoted_portfolio as engine
from candle_study import DAYS, panel, write


def main():
    bars, ids, _, _=panel()
    symbols=list(engine.BASE_13_SYMBOLS)
    bars=bars[:,[ids.index("wallex:"+s) for s in symbols]]
    first=DAYS.index(date(2025,7,1))
    results=[];daily=[]
    for weekday in (0,3):
        for fee in (16,40):
            for arm in ("basket","momentum","residual","low_vol","losers","residual_breadth","basket_breadth"):
                ledger=engine.SelfFinancingLedger(Decimal(1000),fee_rate=Decimal(fee)/10000,fee_in_received_asset=True)
                navs=[]; phases={}
                for i in range(first,len(DAYS)):
                    day=DAYS[i]
                    known=bars[i-42:i,:,3]
                    assert np.isfinite(known).all() and np.isfinite(bars[i,:,0]).all()
                    prices={s:Decimal(str(x)) for s,x in zip(symbols,bars[i,:,0])}
                    if i==first or day.weekday()==weekday:
                        logret=np.diff(np.log(known),axis=0)
                        market=logret[:,symbols.index("BTCUSDT")]
                        beta=(logret-logret.mean(0)).T @ (market-market.mean()) / max(float(((market-market.mean())**2).sum()),1e-12)
                        momentum=logret[-21:].sum(0)
                        residual=momentum-beta*market[-21:].sum()
                        score={"residual":residual,"residual_breadth":residual,"low_vol":-logret.std(0),"momentum":momentum,"losers":-momentum}
                        chosen=np.argsort(-score[arm],kind="stable")[:3] if arm in score else range(len(symbols))
                        exposure=.5 if not arm.endswith("breadth") or (momentum>0).sum()>=7 else .15
                        target={symbols[j]:exposure/len(chosen) for j in chosen}
                        from datetime import datetime,time,UTC
                        ledger.rebalance_to_targets(datetime.combine(day,time(),tzinfo=UTC),target,prices,tradable_symbols=set(prices))
                    nav=float(ledger.mark_nav(prices))
                    key=f"{day.year}-Q{(day.month-1)//3+1}"
                    phases.setdefault(key, [navs[-1] if navs else 1000.])
                    phases[key].append(nav);navs.append(nav)
                    daily.append(dict(arm=arm,weekday=weekday,leg_bp=fee,date=day,nav=nav))
                arr=np.array([1000]+navs)
                results.append(dict(arm=arm,weekday=weekday,leg_bp=fee,net_pct=100*(arr[-1]/1000-1),dd_pct=100*max(1-arr/np.maximum.accumulate(arr)),
                                    fills=len(ledger.fills),fees=float(ledger.total_fees_quote_equiv),
                                    **{k:100*(vals[-1]/vals[0]-1) for k,vals in phases.items()}))
    write("rotation.csv",results);write("rotation_daily.csv",daily)


if __name__=="__main__":
    main()
