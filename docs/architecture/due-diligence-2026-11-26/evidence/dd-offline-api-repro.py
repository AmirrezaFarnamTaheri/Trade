import asyncio,json,sqlite3,tempfile,time
from pathlib import Path
from aiohttp import web
from aiohttp.test_utils import TestClient,TestServer
from gym.api.offline_reviews import install
from gym.services.offline_review_journal import OfflineReviewJournal
async def main():
 with tempfile.TemporaryDirectory() as d:
  p=Path(d)/'review.db'
  with OfflineReviewJournal(p): pass
  holder=sqlite3.connect(p);holder.execute('BEGIN IMMEDIATE')
  app=web.Application();install(app,p)
  async with TestClient(TestServer(app)) as client:
   beat=[]
   async def pulse():
    t=time.perf_counter();await asyncio.sleep(.05);beat.append(time.perf_counter()-t)
   task=asyncio.create_task(pulse());t=time.perf_counter()
   response=await client.get('/api/offline-ticket-reviews');payload=await response.json();await task
   print(json.dumps({'status':response.status,'response':payload,'elapsed_seconds':round(time.perf_counter()-t,3),'heartbeat_delay_seconds':round(beat[0],3)}))
  holder.rollback();holder.close()
asyncio.run(main())
