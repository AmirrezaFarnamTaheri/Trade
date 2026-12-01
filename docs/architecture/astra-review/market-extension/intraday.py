"""Time-separated span selection and short-horizon event returns on real minute bars."""
from datetime import date,datetime,timedelta,UTC
import sqlite3
import numpy as np
from candle_study import OUT,ROOT,write

SYMS=("BTC","ETH","SOL","XRP","DOGE","TRX","BNB","LTC")
START=datetime(2026,11,2,tzinfo=UTC)
ND=24


def main(quote="USDT",expanded=False):
    db=sqlite3.connect(f"file:{(ROOT/'data/live/market.db').as_posix()}?mode=ro",uri=True)
    db.execute("begin")
    symbols=list(SYMS)
    prefix="intraday"
    if expanded:
        prefix="expanded_"+quote
        support=[]
        for inst,base in db.execute("select instrument_id,base from instruments where venue='wallex' and quote=? order by instrument_id",(quote,)):
            n=db.execute("select count(*) from venue_candles where instrument_id=? and resolution='1min' and t>='2026-11-02' and t<'2026-11-09' and cast(v as real)>0",(inst,)).fetchone()[0]
            if n and base!="USDT":support.append((n,base))
        support.sort(key=lambda r:(-r[0],r[1]))
        symbols=[s for _,s in support[:32]]
        write(prefix+"_universe.csv",[dict(base=s,active_calibration_minutes=n,selected=int(s in symbols)) for n,s in support])
    x=np.full((ND*1440,len(symbols),5),np.nan)
    for j,s in enumerate(symbols):
        for t,*vals in db.execute("select t,o,h,l,c,v from venue_candles where instrument_id=? and resolution='1min' and t>=? and t<? order by t",("wallex:"+s+quote,START.isoformat()[:10],str((START+timedelta(days=ND)).date()))):
            k=int((datetime.fromisoformat(t)-START).total_seconds()//60)
            o,h,l,c,v=map(float,vals)
            if min(o,l,c)>0 and h>=max(o,c) and l<=min(o,c) and v>0:
                x[k,j]=o,h,l,c,v
    # Condition on the more active domestic spot/FX markets, independently of USDT test returns.
    refs=("BTC","ETH","TRX","USDT")
    ref=np.full((ND*1440,len(refs)),np.nan)
    for j,s in enumerate(refs):
        for t,c in db.execute("select t,c from venue_candles where instrument_id=? and resolution='1min' and t>=? and t<? and cast(v as real)>0",("wallex:"+s+"TMN",str(START.date()),str((START+timedelta(days=ND)).date()))):
            k=int((datetime.fromisoformat(t)-START).total_seconds()//60)
            if float(c)>0:ref[k,j]=float(c)
    db.close()
    op=x[:,:,0];cl=x[:,:,3]
    def profile(start,stop):
        # Median across assets of last-traded close to last-traded close within adjacent 15-min buckets.
        buckets=ref[start:stop].reshape(-1,15,len(refs))
        levels=np.full((len(buckets),len(refs)),np.nan)
        for k,b in enumerate(buckets):
            for j in range(len(refs)):
                px=b[:,j];valid=px[np.isfinite(px)]
                if len(valid)>=2:levels[k,j]=valid[-1]
        r=np.diff(np.log(levels),axis=0)
        return np.array([np.median(z[np.isfinite(z)]) if np.isfinite(z).sum()>=2 else np.nan for z in r])
    def corr(u,v):
        ok=np.isfinite(u)&np.isfinite(v)
        if ok.sum()<15 or min(np.std(u[ok]),np.std(v[ok]))<1e-12:return np.nan
        return np.corrcoef(u[ok],v[ok])[0,1]
    # Online selection: retain at most five spans with low absolute correlation
    # to prior accepted morning profiles. The afternoon is unseen at selection.
    picks=[];profiles=[];spans=[]
    for day in range(ND):
        i=day*1440
        p=profile(i,i+720);cs=[corr(p,prior) for prior in profiles]
        mx=max(map(abs,cs)) if cs and np.isfinite(cs).all() else (0 if not cs else np.nan)
        accept=len(picks)<5 and np.isfinite(p).sum()>=30 and mx<=.35
        if accept:picks.append(day);profiles.append(p)
        spans.append(dict(date=str((START+timedelta(days=day)).date()),morning_intervals=int(np.isfinite(p).sum()),max_abs_prior=mx,selected=int(accept)))
    write(prefix+"_spans.csv",spans)
    corrs=[]
    for k,d in enumerate(picks):
        for j,e in enumerate(picks[:k]):
            corrs.append(dict(a=spans[d]["date"],b=spans[e]["date"],morning=corr(profiles[k],profiles[j]),
                              afternoon=corr(profile(d*1440+720,(d+1)*1440),profile(e*1440+720,(e+1)*1440))))
    if corrs:write(prefix+"_correlations.csv",corrs)
    rows=[]
    for day in range(7 if expanded else 0,ND):
        for i in range(day*1440+720,(day+1)*1440-32,5):
            window=x[i-30:i]
            for j,s in enumerate(symbols):
                w=window[:,j];valid=w[np.isfinite(w[:,3])]
                near=w[-5:];near=near[np.isfinite(near[:,3])]
                if len(valid)<8 or len(near)<2 or not np.isfinite(w[-1,3]):continue
                last=w[-1];prev=valid[:-1];mom=last[3]/near[0,0]-1
                rel=last[4]/np.median(prev[:,4]);clv=(last[3]-last[2])/max(last[1]-last[2],1e-12)
                flags={"breakout": last[3]>max(prev[:,1]) and rel>=1.5,
                       "washout":last[2]<min(prev[:,2]) and clv>=.7 and rel>=1.5,
                       "momentum":mom>=.003,"drop":mom<=-.003}
                for h in (1,5,15,30):
                    entry,exit=op[i,j],op[i+h,j]
                    peers=op[i+h]/op[i]-1
                    peers[j]=np.nan
                    good=peers[np.isfinite(peers)]
                    ret=exit/entry-1
                    rows.append(dict(date=spans[day]["date"],minute=i%1440,symbol=s,selected=int(day in picks),h=h,
                                     **{n:int(v) for n,v in flags.items()},paired=int(np.isfinite(ret) and len(good)>=2),
                                     gross_bp=10000*ret if np.isfinite(ret) else "",peer_bp=10000*np.median(good) if len(good)>=2 else ""))
    write(prefix+"_events.csv",rows)
    metrics=[]
    for group in ("all","selected","remaining"):
        for h in (1,5,15,30):
            for name in ("all_ready","breakout","washout","momentum","drop"):
                rr=[r for r in rows if (group=="all" or r["selected"]==int(group=="selected")) and r["h"]==h and (name=="all_ready" or r[name])]
                gg=[r for r in rr if r["paired"]]
                if not gg:continue
                means=lambda a:float(np.mean(a))
                v=np.array([r["gross_bp"] for r in gg]);edge=v-[r["peer_bp"] for r in gg]
                metrics.append(dict(group=group,minutes=h,signal=name,ready=len(rr),paired=len(gg),dates=len(set(r["date"] for r in gg)),
                                    mean_gross_bp=means(v),median_gross_bp=float(np.median(v)),peer_lift_bp=means(edge),
                                    mean_net_fee_bp=means(((1+v/10000)*(1-.0016)/(1+.0016)-1)*10000)))
    write(prefix+"_metrics.csv",metrics)


if __name__=="__main__":main()
