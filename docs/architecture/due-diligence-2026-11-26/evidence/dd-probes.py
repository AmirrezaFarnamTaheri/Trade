import json,tempfile,asyncio,time,sqlite3,threading
from pathlib import Path
from datetime import UTC,datetime,timedelta
from gym.services.experiments.champion_forward_journal import score_champion_forward_journal,_rebalance_forward_event,_resolve_event_prices,append_jsonl_locked
from gym.adapters.store import MarketDB
results={}
with tempfile.TemporaryDirectory() as d:
 p=Path(d)/'journal.jsonl'
 r={"slot_key":"one","as_of":"2026-11-26T00:00:00+00:00","blended_weights":{"BTCUSDT":1.0},"live_quotes":{"BTCUSDT":{"wallex_mid":100.0}},"cash_weight":0}
 p.write_text(json.dumps(r)+'\n')
 results['single_event_fee']=score_champion_forward_journal(p,Path(d)/'missing.db',leg_fee_bps=100)
 units={'ZZZ':10.0}
 results['alphabetical_rotation']={'result':_rebalance_forward_event(0.0,units,{'AAA':1.0},{'AAA':100,'ZZZ':100},1000,0,set()),'units_after':units}
 units={}
 cash,fees,fills=_rebalance_forward_event(100.0,units,{'AAA':1.0},{'AAA':100},1000,100,set())
 results['fee_on_requested_not_filled']={'cash':cash,'fees':fees,'units':units,'expected_fee_for_100_inclusive_spend':100-100/1.01}
 stale={'live_quotes':{'BTCUSDT':{'nobitex_mid':1.0,'nobitex_ts':'2020-01-01T00:00:00Z','wallex_mid':100.0,'wallex_ts':'2026-11-26T00:00:00Z','recommended_venue':'wallex'}}}
 results['stale_quote_chosen']=_resolve_event_prices(stale,{},datetime(2026,11,26,tzinfo=UTC))
 p.with_suffix('.jsonl.lock').touch()
 try:append_jsonl_locked(p,{'slot_key':'two'},timeout_s=.06)
 except Exception as e:results['orphan_lock']=type(e).__name__
 db=MarketDB(Path(d)/'m.db');locker=sqlite3.connect(Path(d)/'m.db',check_same_thread=False,isolation_level=None);locker.execute('BEGIN IMMEDIATE')
 async def go():
  stamps=[]
  async def beat():
   for _ in range(10): stamps.append(time.perf_counter());await asyncio.sleep(.01)
  task=asyncio.create_task(beat());await asyncio.sleep(.02)
  release=threading.Thread(target=lambda:(time.sleep(.25),locker.execute('ROLLBACK')));release.start()
  started=time.perf_counter();db.add_quality(datetime.now(UTC),None,'PROBE','test');elapsed=time.perf_counter()-started
  await task;release.join();return {'sync_write_wait_s':elapsed,'max_heartbeat_gap_s':max(b-a for a,b in zip(stamps,stamps[1:]))}
 results['async_writer_lock']=asyncio.run(go());db.c.close();locker.close()
print(json.dumps(results,indent=2))
