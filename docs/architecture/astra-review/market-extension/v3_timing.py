"""Execute fixed approved gross quantities with chronological cash and inventory limits."""
from collections import defaultdict
from datetime import timedelta
from candle_study import write

def replay(approved,hourly,byday,dates):
    details=[];summ=[]
    for horizon in (0,12,24):
        for bp in ((0,) if not horizon else (25,50)):
            orders=[]
            for seq,f in enumerate(approved):
                t=f.ts;px=float(f.price);buy=f.side=='BUY';threshold=px*(1+(-1 if buy else 1)*bp/10000)
                when=t;price=px;why='daily_open'
                if horizon:
                    price=None
                    for j in range(1,horizon+1):
                        bar=hourly[f.symbol].get(t+timedelta(hours=j))
                        if bar and ((bar<=threshold if buy else bar>=threshold) or j==horizon):
                            price=bar;when=t+timedelta(hours=j);why='timeout' if j==horizon else 'trigger';break
                    if price is None:when=t+timedelta(hours=horizon);why='unobserved_timeout'
                orders.append((when,t,seq,f,price,why))
            cash=1000.;units=defaultdict(float);pending=0;shortfall=0;completed=0
            for when,t,seq,f,price,why in sorted(orders,key=lambda row:(row[0],row[1],row[3].side=='BUY',row[2])):
                qty=float(f.gross_qty);filled=0.
                if price and when<=dates[-1]:
                    if f.side=='BUY':
                        filled=min(qty,cash/price);cash-=filled*price;units[f.symbol]+=filled*.9984
                    else:
                        filled=min(qty,units[f.symbol]);cash+=filled*price*.9984;units[f.symbol]-=filled
                    shortfall+=filled*(price-float(f.price))*(1 if f.side=='BUY' else -1)
                pending+=int(filled<qty-1e-9);completed+=int(filled>0)
                details.append(dict(horizon=horizon,threshold_bp=bp,signal=t,symbol=f.symbol,side=f.side,approved_qty=qty,filled_qty=filled,execution=when,price=price,reason=why))
            nav=cash+sum(q*byday[s][dates[-1]].open for s,q in units.items())
            summ.append(dict(horizon=horizon,bp=bp,approved=len(approved),filled_or_partial=completed,partial_or_unresolved=pending,net_pct=(nav/1000-1)*100,shortfall_usdt=shortfall))
    write('v3_timing_orders.csv',details);write('v3_timing_results.csv',summ)
