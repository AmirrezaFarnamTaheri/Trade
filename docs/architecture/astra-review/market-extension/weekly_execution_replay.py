"""Paired six-month execution paths on the frozen spot allocation."""
from dataclasses import replace
from decimal import Decimal
import pandas as pd
from PIL import Image,ImageDraw,ImageFont
from candle_study import OUT,ROOT
import gym.services.promoted_portfolio as e

start=pd.Timestamp("2026-05-28",tz="UTC")
end=pd.Timestamp("2026-11-28",tz="UTC")
db=e.open_readonly_market_db(ROOT/"data/live/market.db")
try:
    with e.readonly_snapshot(db):
        panel={s:e.load_keyed_candles(db,s,"1d",as_of=end) for s in e.BASE_13_SYMBOLS}
        hours={s:{b.ts_start:b for b in e.load_keyed_candles(db,s,"1h",as_of=end,limit=10000)
                  if start<=b.ts_start<end} for s in panel}
finally:
    db.close()
targets,_,_=e.build_frozen_slow_targets(panel)
dates=sorted(t for t in targets if start<=t<end)
rows=[]
for name,slots in (("opening",(0,)),("six_hourly",(0,6,12,18))):
    r=e.run_reference_portfolio_arm(panel,targets,dates,replace(e.SlowCorePolicy(),leg_fee_rate=.004),
                            Decimal(1000),daily=True,hourly=hours,slots=slots)
    nav=pd.Series(r["daily_nav"],dtype=float)
    nav.index=pd.to_datetime(nav.index,utc=True)
    previous=1000
    for _,g in nav.groupby((nav.index-start).days//7):
        rows.append(dict(arm=name,end=g.index[-1].date(),balance=g.iloc[-1],
                         weekly_pct=100*(g.iloc[-1]/previous-1),compound_pct=100*(g.iloc[-1]/1000-1)))
        previous=g.iloc[-1]
d=pd.DataFrame(rows)
d.to_csv(OUT/"canonical_weekly_execution.csv",index=False)
im=Image.new("RGB",(1200,730),"white")
draw=ImageDraw.Draw(im)
def txt(x,y,s,n=18,c="#273547"):
    draw.text((x,y),s,font=ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf",n),fill=c)
txt(40,12,"Astra spot execution replay  |  1,000 USDT",32)
txt(40,62,"28 May - 27 November 2026    /    40 bp per fill    /    final week contains two days")
colors={"opening":"#325CA8","six_hourly":"#AD5418"}
for i,(name,c) in enumerate(colors.items()):
    txt(50+i*370,101,name.replace("_"," ").title(),20,c)
for top,col,title in [(170,"weekly_pct","Weekly return (%)"),(460,"compound_pct","Cumulative compounded return (%)")]:
    txt(40,top-26,title,20)
    lo=min(0,d[col].min())-.5
    hi=max(0,d[col].max())+.5
    def y(v):return top+181-(v-lo)*175/(hi-lo)
    for v in [lo,0,hi]:
        draw.line((80,y(v),1150,y(v)),fill="#d5dbe1")
        txt(10,y(v)-12,f"{v:.1f}",16)
    for name,g in d.groupby("arm"):
        pts=[(85+i*1060/(len(g)-1),y(v)) for i,v in enumerate(g[col])]
        draw.line(pts,fill=colors[name],width=3)
    for i in (0,6,12,18,26):txt(pts[i][0]-25,top+192,g.iloc[i].end.strftime("%d %b"),16)
im.save(OUT/"canonical_weekly_execution.png")
print(d.groupby("arm").tail(1))
