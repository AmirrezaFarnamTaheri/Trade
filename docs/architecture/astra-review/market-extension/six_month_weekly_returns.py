"""Cold-start paper replay of a May 28 pilot activation and weekly chart."""
import json
from decimal import Decimal
from dataclasses import replace
import pandas as pd
from PIL import Image, ImageDraw, ImageFont
from candle_study import OUT, ROOT
import gym.services.promoted_portfolio as engine

start = pd.Timestamp("2026-05-28", tz="UTC")
end = pd.Timestamp("2026-11-28", tz="UTC")
policy = json.loads((ROOT/"data/live/arm-policy.json").read_text())
db = engine.open_readonly_market_db(ROOT/"data/live/market.db")
with engine.readonly_snapshot(db):
    panel = {s:engine.load_keyed_candles(db,s,"1d") for s in engine.BASE_13_SYMBOLS}
    capacity = engine._load_opening_capacity(db,end)
db.close()
targets, _, _ = engine.build_frozen_slow_targets(panel)
dates = sorted(t for t in targets if start <= t < end)
assert dates[0] == start and len(dates)==(dates[-1]-start).days+1
pilot = {}
for symbol in policy["symbols"]:
    for bar in panel[symbol]:
        qty = capacity.get(bar.ts_start,{}).get(symbol)
        if qty and bar.open>0:
            pilot.setdefault(bar.ts_start,{})[symbol]=min(qty,Decimal(policy["max_order_quote"])/Decimal(str(bar.open)))
rows=[]
for arm,limits in (("one_activation",{t:v for t,v in pilot.items() if t<start+pd.Timedelta(days=policy["expires_days"])}),("renewed_pilot",pilot),("full_strategy",capacity)):
    r=engine.run_reference_portfolio_arm(panel,targets,dates,replace(engine.SlowCorePolicy(),leg_fee_rate=.004),Decimal(1000),daily=True,fill_limits=limits)
    daily=pd.Series(r["daily_nav"],dtype=float)
    daily.index=pd.to_datetime(daily.index,utc=True)
    daily=daily.sort_index()
    previous=1000.
    for _,g in daily.groupby((daily.index-start).days//7):
        nav=g.iloc[-1]
        rows.append(dict(arm=arm,start=g.index[0].date(),end=g.index[-1].date(),days=len(g),balance=nav,weekly_pct=100*(nav/previous-1),compound_pct=100*(nav/1000-1)))
        previous=nav
    print(arm,dates[-1],r["fills"],previous,flush=True)
d=pd.DataFrame(rows)
d.to_csv(OUT/"six_month_weekly_returns.csv",index=False)
colors={"one_activation":"#315cb5","renewed_pilot":"#ba611a","full_strategy":"#227b60"}
im=Image.new("RGB",(1350,860),"white")
p=ImageDraw.Draw(im)
def font(n):
    return ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf",n)
def label(x,y,s,n=19,c="#26354a"):
    p.text((x,y),s,font=font(n),fill=c)
label(50,17,"$1,000 cold-start replay  |  Weekly performance",34)
label(50,68,f"28 May to {dates[-1]:%d %b %Y}   /   USDT   /   40 bp per fill   /   historical simulation")
for i,(arm,name) in enumerate(zip(colors,["One 7-day pilot activation","Continuously renewed pilot","13-market spot reference"])):
    x=65+i*430
    p.line((x,123,x+36,123),fill=colors[arm],width=5)
    label(x+44,107,name)
for y,col,title in ((188,"weekly_pct","Weekly return (%)"),(520,"compound_pct","Compounded return since launch (%)")):
    label(50,y-31,title,23)
    lo=min(-.5,d[col].min())*1.12
    hi=max(.5,d[col].max())*1.12
    def py(v):return y+224-(v-lo)/(hi-lo)*215
    for v in [lo,0,hi]:
        p.line((93,py(v),1290,py(v)),fill="#ced6de",width=1)
        label(14,py(v)-13,f"{v:.1f}",17)
    for arm in reversed(colors):
        g=d[d.arm==arm]
        pts=[(100+i*1185/(len(g)-1),py(v)) for i,v in enumerate(g[col])]
        p.line(pts,fill=colors[arm],width=3)
        for i in list(range(0,len(g),5))+([len(g)-1] if (len(g)-1)%5>1 else []):
            label(pts[i][0]-22,y+231,g.iloc[i].end.strftime("%d %b"),15)
label(50,809,"Each point ends a seven-day launch week or the final available partial week. Expired accounts retain any inventory.",18)
im.save(OUT/"six_month_weekly_returns.png")

