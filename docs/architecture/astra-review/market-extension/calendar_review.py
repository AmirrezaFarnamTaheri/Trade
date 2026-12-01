"""Generate per-window decision and horizon reviews from the replay receipts."""
from pathlib import Path
import pandas as pd
out=Path(__file__).resolve().parent/'calendar25'
read=lambda n:pd.read_csv(out/(n+'.csv'))
r=read('reviews'); a=read('arms'); f=read('fills'); z=read('intervals')
daily=read('daily').query("arm=='incumbent'")
x=read('decisions'); forward=pd.read_csv(out.parent/'decisions.csv')
x=x.merge(forward[['date','symbol','next_7d_pct']],on=['date','symbol'],validate='many_to_one')
ends=a.query("arm=='incumbent'").set_index('window').end
x=x[pd.to_datetime(x.date)+pd.Timedelta(days=7)<=pd.to_datetime(x.window.map(ends))]
x['peer_lift']=x.next_7d_pct-x.groupby(['window','date']).next_7d_pct.transform('median')
x.groupby(['window','action']).agg(observations=('next_7d_pct','count'),mean_7d_pct=('next_7d_pct','mean'),mean_relative_pp=('peer_lift','mean')).to_csv(out/'forward.csv')
assert len(r)==25 and len(f)==a.query("arm=='incumbent'").fills.sum()
assert daily.groupby('window').size().min()>=28
ages=[]
for (w,s),g in f.groupby(['window','symbol']):
    start=None
    for v in g.itertuples():
        if v.action=='enter':start=pd.Timestamp(v.date)
        if v.action=='exit':
            ages.append(dict(window=w,symbol=s,start=start.date(),end=v.date,days=(pd.Timestamp(v.date)-start).days,closed=True));start=None
    if start is not None:
        en=ends[w];ages.append(dict(window=w,symbol=s,start=start.date(),end=en,days=(pd.Timestamp(en)-start).days,closed=False))
pd.DataFrame(ages).to_csv(out/'holding.csv',index=False)
parts=[]
for row in r.itertuples():
    w=row.window;b=a[(a.window==w)&(a.arm=='incumbent')].iloc[0]
    sub=z[z.window==w];g=f[f.window==w];ex=read('execution');rs=read('reserve')
    alts=pd.concat([ex[ex.window==w],rs[rs.window==w]])[['arm','net']]
    alts=pd.concat([alts,a[a.window==w][['arm','ret_pct']].rename(columns={'ret_pct':'net'})])
    best=alts.sort_values('net',ascending=False).iloc[0]
    parts.append(f"### {w}\n\n{row.net:+.2f}% net, {b.max_dd_pct:.2f}% maximum drawdown, {row.mean_exposure:.0%} average invested. {row.fills} fills on {row.trade_days}/{row.days} days, including {sum(g.action=='enter')} opened and {sum(g.action=='exit')} fully closed positions. Fees were {row.fees:.2f} USDT. The lowest instrument contribution was {row.weakest_asset} ({row.asset_pnl:+.2f} USDT). The worst day was {row.worst_day} ({row.worst_pct:+.2f}%). The highest-return tested configuration was {best.arm} ({best.net:+.2f}%).")
    lines=[]
    for h in ['3','7','14','month']:
        v=sub[sub.horizon.astype(str)==h]
        if h!='month':v=v[v.days==int(h)]
        lo=v.loc[v.net.idxmin()];hi=v.loc[v.net.idxmax()]
        lines.append(f"{h} | {lo.start} | {lo.net:+.2f}% | {hi.start} | {hi.net:+.2f}%")
    parts.append("Interval | Worst start | Return | Best start | Return\n---|---|---:|---|---:\n"+'\n'.join(lines))
(out/'WINDOWS.md').write_text('# Individual window reviews\n\nIntervals start at the window boundary. Extremes below use complete intervals. All daily observations, including idle days, are in [daily.csv](daily.csv). Contributions mark held units from open to open before fees. Rankings use historical returns rounded to two decimals and ties can occur.\n\n'+'\n\n'.join(parts))
