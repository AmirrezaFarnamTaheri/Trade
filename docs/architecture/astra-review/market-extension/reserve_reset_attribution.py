"""Measure upside forgone versus downside avoided at equal starting wealth."""
from pathlib import Path
import pandas as pd

out = Path(__file__).resolve().parent
p = pd.read_csv(out / "native_capacity_resets.csv")
rows = []
for (window, fee), g in p.groupby(["window","fee"]):
    r = g.set_index("capital")
    for capital in (1000,100000):
        # Independent cold start with 100k total wealth. Cash reserve earns zero.
        account = r.loc[capital]
        rows.append(dict(window=window, months=int(window.split("m-")[0]), fee=fee,
                         active_capital=capital, pnl=capital*account.ret/100,
                         reference_pnl=100000*r.loc[100000,"ret"]/100))
d = pd.DataFrame(rows)
d["saved"] = d.pnl-d.reference_pnl
d.to_csv(out / "reserve_reset_attribution.csv",index=False)
for fee,g in d.query("active_capital==1000").groupby("fee"):
    print(fee,g.groupby(g.reference_pnl>0).saved.agg(["count","median","min","max"]))
    print(g.groupby("months").saved.median())
