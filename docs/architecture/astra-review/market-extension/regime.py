"""Causal stock-selection and cash/gold ablations across entry schedules and windows."""
from datetime import UTC,date,datetime,time
from decimal import Decimal
import numpy as np
import gym.services.promoted_portfolio as engine
from candle_study import DAYS, panel,write


def main():
    bars,ids,_,_=panel();symbols=list(engine.BASE_13_SYMBOLS)
    bars=bars[:,[ids.index("wallex:"+s) for s in symbols]]
    gold=symbols.index("XAUTUSDT");crypto=[j for j in range(len(symbols)) if j!=gold]
    first=DAYS.index(date(2025,7,1));results=[];trace=[];windows=[];experts={}
    gated_lowvol=("hysteresis_lowvol","lowvol_cash","gold_leg_only")
    for arm in ("half_crypto","half_gold","static_mix","breadth_cash","breadth_gold","hysteresis_gold",*gated_lowvol,"rebound_probe","always_lowvol"):
        for days in (1,7,14):
            for fee in (16,40):
                ledger=engine.SelfFinancingLedger(Decimal(1000),fee_rate=Decimal(fee)/10000)
                navs=[];prior_state=False;daily=[];weights=[]
                for i in range(first,len(DAYS)):
                    px=bars[i,:,0];assert np.isfinite(px).all()
                    prices={s:Decimal(str(x)) for s,x in zip(symbols,px)}
                    cc=bars[i-42:i,:,3];assert np.isfinite(cc).all()
                    mom=cc[-1]/cc[-22]-1
                    br=np.mean(mom[crypto]>0)
                    breadth5=np.mean(cc[-1,crypto]>cc[-6,crypto])
                    gold_up=mom[gold]>0
                    if (i-first)%days==0:
                        on=br>=.5
                        if arm in ("hysteresis_gold","rebound_probe",*gated_lowvol):
                            on=br>=.40 if prior_state else br>=.65
                        prior_state=on
                        chosen=crypto
                        if arm in (*gated_lowvol,"always_lowvol"):
                            sd=np.diff(np.log(cc[:,crypto]),axis=0).std(0)
                            chosen=[crypto[j] for j in np.argsort(sd)[:3]]
                        cw=.5 if on else 0.;gw=.5 if not on and gold_up else 0.
                        if arm=="half_crypto":cw,gw=.5,0.
                        elif arm=="half_gold":cw,gw=0.,.5
                        elif arm=="static_mix":cw,gw=.25,.25
                        elif arm=="breadth_cash":gw=0.
                        elif arm=="lowvol_cash":gw=0.
                        elif arm=="gold_leg_only":cw=0.
                        elif arm=="always_lowvol":cw,gw=.5,0.
                        elif arm=="rebound_probe" and not on and breadth5>=.75:
                            cw=.15;gw=min(gw,.35)
                        target={symbols[j]:cw/len(chosen) for j in chosen};target[symbols[gold]]=gw
                        fills=ledger.rebalance_to_targets(datetime.combine(DAYS[i],time(),tzinfo=UTC),target,prices,tradable_symbols=set(prices))
                        trace.append(dict(date=DAYS[i],arm=arm,schedule_days=days,fee_bp=fee,breadth_21d=br,breadth_5d=breadth5,
                                          gold_mom=mom[gold],risk_on=int(on),crypto_target=cw,gold_target=gw,
                                          crypto_names="|".join(symbols[j] for j in chosen if cw),fills=len(fills)))
                    nav=float(ledger.mark_nav(prices));navs.append(nav);daily.append((DAYS[i],nav))
                    if days==7 and fee==16:weights.append(dict(target))
                v=np.array([1000]+navs)
                if days==7 and fee==16:experts[arm]=(np.array(navs),weights)
                results.append(dict(arm=arm,schedule_days=days,fee_bp=fee,return_pct=100*(v[-1]/1000-1),dd_pct=100*max(1-v/np.maximum.accumulate(v)),
                                    fills=len(ledger.fills),fees=float(ledger.total_fees_quote_equiv)))
                for scale in ("3d","7d","14d","month","quarter"):
                    key=None
                    for k,(dt,nav) in enumerate(daily):
                        slot=((dt.year,dt.month) if scale=="month" else (dt.year,(dt.month-1)//3) if scale=="quarter" else k//int(scale[:-1]))
                        if slot!=key:
                            start=k;key=slot
                            row=dict(arm=arm,schedule_days=days,fee_bp=fee,horizon=scale,start=dt)
                            windows.append(row)
                        row.update(end=dt,days=k-start+1,net_pct=100*(nav/v[start]-1))
    write("regime_results.csv",results);write("regime_decisions.csv",trace);write("regime_windows.csv",windows)
    # Select using only previous marked results. Every comparison below begins
    # after the same 126-session warm-up with its own 1,000 USDT cash account.
    family=("half_gold","half_crypto","breadth_cash","hysteresis_lowvol")
    policies=[(arm,0,7) for arm in family]+[("equal_blend",0,7)]
    policies += [("select",look,schedule) for look in (63,126) for schedule in (7,28)]
    records=[];switches=[]
    for policy,look,schedule in policies:
        ledger=engine.SelfFinancingLedger(Decimal(1000),fee_rate=Decimal(".0016"))
        path=[1000.];pick=policy;quarters={};previous=1000.;previous_pick=None
        for j in range(126,len(DAYS)-first):
            i=j+first;dt=DAYS[i];prices={s:Decimal(str(px)) for s,px in zip(symbols,bars[i,:,0])}
            # Match the experts' original weekly clock; enter also on the first test day.
            if (j-126)%schedule==0 and policy=="select":
                scores={}
                for expert in family:
                    hist=experts[expert][0][j-look:j]
                    scores[expert]=hist[-1]/hist[0]-1-max(1-hist/np.maximum.accumulate(hist))
                pick=max(scores,key=scores.get)
                if scores[pick]<=0:pick="cash"
                switches.append(dict(date=dt,lookback=look,schedule=schedule,chosen=pick,changed=int(previous_pick!=pick),
                                     **scores));previous_pick=pick
            if (j-126)%7==0:
                if pick=="equal_blend":
                    target={s:sum(experts[e][1][j].get(s,0) for e in family)/len(family) for s in symbols}
                else:target={} if pick=="cash" else experts[pick][1][j]
                ledger.rebalance_to_targets(datetime.combine(dt,time(),tzinfo=UTC),target,prices,tradable_symbols=set(prices))
            nav=float(ledger.mark_nav(prices));path.append(nav)
            key=f"{dt.year}-Q{(dt.month-1)//3+1}"
            if key not in quarters:base=previous
            quarters[key]=100*(nav/base-1);previous=nav
        arr=np.array(path);records.append(dict(policy=policy,lookback=look,schedule=schedule,start=DAYS[first+126],end=DAYS[-1],
            net_pct=100*(arr[-1]/1000-1),dd_pct=100*max(1-arr/np.maximum.accumulate(arr)),
            fills=len(ledger.fills),fees=float(ledger.total_fees_quote_equiv),**quarters))
    write("rolling_policy.csv",records);write("rolling_choices.csv",switches)


if __name__=="__main__":main()
