"""Decode public Bybit prints from the displayed order book."""

from ..domain.market_models import decimal
from ..domain.model import EVENT_CLOCK_PROVEN, TradeTick
from .bybit_depth import _clock, _counter


def parse_depth_trades(message, symbol, received, epoch):
    rows = message["data"]
    if message["type"] != "snapshot" or type(rows) is not list or not 1 <= len(rows) <= 1024:
        raise ValueError("invalid Bybit trade publication")
    published = _clock(message["ts"])
    if published > received:
        raise ValueError("Bybit trade publication follows receipt")
    for row in rows:
        blocked, rpi = row.get("BT", False), row.get("RPI", False)
        if type(blocked) is not bool or type(rpi) is not bool or row["s"] != symbol:
            raise ValueError("invalid Bybit trade flags or symbol")
        if blocked or rpi:
            continue
        ident, side, event = row["i"], row["S"], _clock(row["T"])
        if type(ident) is not str or not 1 <= len(ident) <= 256 or side not in ("Buy", "Sell") or event > published:
            raise ValueError("invalid Bybit trade identity, side or clock")
        yield TradeTick(symbol, event, received, decimal(row["p"], positive=True),
                        decimal(row["v"], positive=True), side.upper(), ts_pub=published, ts_recv=received,
                        provider_seq=_counter(row["seq"]), connection_epoch=epoch,
                        clock_status=EVENT_CLOCK_PROVEN, trade_id=ident)
