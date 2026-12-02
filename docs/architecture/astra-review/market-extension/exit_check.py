import pandas as pd
from candle_study import OUT
s=pd.read_csv(OUT/'exit_grid.csv')
k=['minutes','look','signal','hold','side']
p=s.melt(id_vars=k+['split','weeks'],var_name='exit').pivot(index=k+['exit'],columns='split',values=['value','weeks'])
q=p[(p.weeks.train>=8)&(p.weeks.validation>=4)&(p.value.train>0)&(p.value.validation>0)]
print('positive train and validation eligible:',len(q))
print(s.groupby(['minutes','split']).weeks.max())
if len(q):print(q.sort_values(('value','validation')).tail(1))
