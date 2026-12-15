"""Binance public data archive (data.binance.vision): the coin universe, checked downloads and daily loaders.

Every downloaded file is checked against its published SHA-256 before it is kept. Files already cached are not fetched
again, so `fetch` can be rerun after an interruption.

    uv run --no-sync python scripts/binance_archive.py fetch
"""
import argparse
import csv
import hashlib
import http.client
import io
import json
import re
import sys
import time
import urllib.parse
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from statistics import fmean, median

sys.path.insert(0, str(Path(__file__).resolve().parent))
import long_history_study as study  # noqa: E402

from gym.domain.forecast_evaluation import MAX_RESEARCH_CLOSES  # noqa: E402
from gym.domain.market_models import decimal  # noqa: E402
from gym.domain.model import iso, parse_observation_time  # noqa: E402
from gym.domain.strategy import digest  # noqa: E402

ARCHIVE = "https://data.binance.vision"
LISTING = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
FUNDING_PREFIX, SPOT_PREFIX = "data/futures/um/monthly/fundingRate/", "data/spot/monthly/klines/"
CACHE = study.CACHE
MIN_VOLUME, VOLUME_DAYS = 5_000_000.0, 30  # median daily quote volume, in USDT, over the previous 30 days
INTRADAY_SECONDS = {"1m": 60, "3m": 180, "5m": 300, "15m": 900, "30m": 1800, "1h": 3600}
MAX_ARCHIVE_BYTES = 64 * 1024 * 1024  # One monthly spot archive, compressed or expanded.
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def get(url, attempts=5):
    """The archive drops a connection now and then under load; retry with backoff, then give up loudly."""
    for attempt in range(attempts):
        try:
            return study.get(url)
        except (OSError, http.client.HTTPException):
            if attempt == attempts - 1:
                raise
            time.sleep(2 ** attempt)
    raise AssertionError("unreachable")


def listing(prefix):
    """Every key or sub-folder name directly under an archive prefix."""
    names, marker = [], ""
    while True:
        url = f"{LISTING}?delimiter=/&prefix={urllib.parse.quote(prefix)}" + (f"&marker={urllib.parse.quote(marker)}" if marker else "")
        text = get(url).decode()
        found = re.findall(r"<Prefix>([^<]+)</Prefix>", text)[1:] + re.findall(r"<Key>([^<]+)</Key>", text)
        names += found
        if "<IsTruncated>true" not in text or not found:
            return [urllib.parse.unquote(name.rstrip("/").rsplit("/", 1)[1]) for name in names]
        marker = found[-1]


def universe():
    """USDT perpetuals that also trade spot against USDT."""
    perpetuals = {s for s in listing(FUNDING_PREFIX) if s.endswith("USDT")}
    return sorted(perpetuals & set(listing(SPOT_PREFIX)))


def _download(job):
    url, path = job
    body, expected = get(url), get(url + ".CHECKSUM").split()[0].decode()
    if hashlib.sha256(body).hexdigest() != expected:
        raise SystemExit(f"checksum mismatch for {path.name}; file not kept")
    part = path.with_suffix(".part")
    part.write_bytes(body)
    part.replace(path)


def _missing(symbol):
    jobs = []
    for prefix, folder in ((f"{FUNDING_PREFIX}{symbol}/", CACHE / "funding"), (f"{SPOT_PREFIX}{symbol}/1d/", CACHE / "1d")):
        folder.mkdir(parents=True, exist_ok=True)
        jobs += [(f"{ARCHIVE}/{urllib.parse.quote(prefix + name)}", folder / name) for name in listing(prefix)
                 if name.endswith(".zip") and not (folder / name).exists()]
    return jobs


def fetch(symbols, workers=64):
    with ThreadPoolExecutor(workers) as pool:
        jobs = [job for found in pool.map(_missing, symbols) for job in found]
        print(f"{len(symbols)} coins; {len(jobs)} files to download", flush=True)
        for done, _ in enumerate(pool.map(_download, jobs), 1):
            if done % 1000 == 0:
                print(f"  {done} downloaded", flush=True)


def _rows(paths):
    for path in sorted(paths):
        with zipfile.ZipFile(path) as archive:
            for name in archive.namelist():
                yield from (row for row in csv.reader(io.TextIOWrapper(archive.open(name), encoding="utf-8"))
                            if row and row[0].isdigit())


def _day(value):
    seconds = int(value) / 1e6 if int(value) > 1e14 else int(value) / 1e3  # spot files moved to microseconds in 2025
    return datetime.fromtimestamp(seconds, UTC).strftime("%Y-%m-%d")


def spot_daily(symbol):
    """Daily bars as columns: days, open, high, low, close, quote volume (USDT)."""
    rows = {_day(r[0]): tuple(float(r[k]) for k in (1, 2, 3, 4, 7)) for r in _rows((CACHE / "1d").glob(f"{symbol}-1d-*.zip"))}
    days = sorted(rows)
    columns = list(zip(*(rows[d] for d in days), strict=True)) if days else [(), (), (), (), ()]
    return {"days": days, "open": list(columns[0]), "high": list(columns[1]), "low": list(columns[2]),
            "close": list(columns[3]), "volume": list(columns[4])}


def daily_funding(symbol):
    """Mean settled funding rate per UTC day."""
    by_day = {}
    for row in _rows((CACHE / "funding").glob(f"{symbol}-fundingRate-*.zip")):
        by_day.setdefault(_day(row[0]), []).append(float(row[2]))
    return {day: fmean(rates) for day, rates in by_day.items()}


def liquid(volumes):
    """Whether each day's previous 30 days had a median quote volume of at least MIN_VOLUME."""
    return [i >= VOLUME_DAYS and median(volumes[i - VOLUME_DAYS:i]) >= MIN_VOLUME for i in range(len(volumes))]


def _read_archive_file(path, url, *, fetch_missing, maximum):
    if path.exists():
        if path.stat().st_size > maximum:
            raise ValueError(f"archive input exceeds byte limit: {path.name}")
        body = path.read_bytes()
    elif fetch_missing:
        body = get(url)
    else:
        raise FileNotFoundError(path)
    if not body or len(body) > maximum:
        raise ValueError(f"empty or oversized archive input: {path.name}")
    return body


def _cache_archive_file(path, body):
    """Keep verified new files; never replace an existing cached revision."""
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as file:
        file.write(body)


def _checked_spot_archive(path, url, *, fetch_missing):
    checksum_path = path.with_suffix(".zip.CHECKSUM")
    checksum = _read_archive_file(checksum_path, url + ".CHECKSUM", fetch_missing=fetch_missing, maximum=4096)
    tokens = checksum.decode("ascii").split()
    if (len(tokens) != 2 or not re.fullmatch(r"[a-f0-9]{64}", tokens[0])
            or tokens[1].removeprefix("*") != path.name):
        raise ValueError(f"invalid named checksum for {path.name}")
    body = _read_archive_file(path, url, fetch_missing=fetch_missing, maximum=MAX_ARCHIVE_BYTES)
    identity = hashlib.sha256(body).hexdigest()
    if identity != tokens[0]:
        raise ValueError(f"checksum mismatch for {path.name}")
    _cache_archive_file(path, body)
    _cache_archive_file(checksum_path, checksum)
    return body, {"name": path.name, "url": url, "sha256": identity,
                  "checksum_sha256": hashlib.sha256(checksum).hexdigest()}


def _archive_ticks(at, scale):
    return ((at - EPOCH) // timedelta(seconds=1)) * scale


def _intraday_month_rows(body, name, year, month, seconds, start, end):
    """Read exact prices, validating the archive's inclusive source close clock."""
    month_start = datetime(year, month, 1, tzinfo=UTC)
    month_end = datetime(year + (month == 12), month % 12 + 1, 1, tzinfo=UTC)
    scale = 1000 if year < 2025 else 1_000_000
    lower, upper = _archive_ticks(month_start, scale), _archive_ticks(month_end, scale)
    ticks = seconds * scale
    previous = None
    with zipfile.ZipFile(io.BytesIO(body)) as zf:
        members = zf.infolist()
        if len(members) != 1 or members[0].filename != name.removesuffix(".zip") + ".csv":
            raise ValueError(f"unexpected CSV member in {name}")
        if members[0].file_size > MAX_ARCHIVE_BYTES:
            raise ValueError(f"expanded archive exceeds byte limit: {name}")
        with io.TextIOWrapper(zf.open(members[0]), encoding="utf-8", newline="") as file:
            for i, row in enumerate(csv.reader(file)):
                if (i == 0 and len(row) == 12 and row[0].lower().replace(" ", "_") == "open_time"
                        and row[6].lower().replace(" ", "_") == "close_time"):
                    continue
                if len(row) != 12 or any(not re.fullmatch(r"[0-9]{1,16}", row[k]) for k in (0, 6)):
                    raise ValueError(f"malformed kline in {name}")
                opened, closed = int(row[0]), int(row[6])
                if (not lower <= opened < upper or opened % ticks or closed != opened + ticks - 1
                        or (previous is not None and opened <= previous)):
                    raise ValueError(f"invalid, duplicate or unordered kline clock in {name}")
                previous = opened
                at = EPOCH + timedelta(seconds=opened // scale)
                if start <= at < end:
                    decimal(row[4], "close", positive=True)
                    yield {"start_at": iso(at), "end_at": iso(at + timedelta(seconds=seconds)), "close": row[4]}


def prepare_spot_intraday(symbol, interval, start, end, train_end, *, cache=CACHE,
                          assembled_at=None, fetch_missing=False):
    """Build the existing research input and a separate byte-bound archive manifest.

    Cached ZIPs require their named published checksum sidecars. Missing files
    may be fetched explicitly. This verifies consistency, not independent
    custody, original publication clocks or venue execution evidence.
    """
    if not isinstance(symbol, str) or not re.fullmatch(r"[A-Z0-9]{2,30}", symbol) or interval not in INTRADAY_SECONDS:
        raise ValueError("a Binance spot symbol and 1m..1h base clock are required")
    start, end, boundary = map(parse_observation_time, (start, end, train_end))
    seconds = INTRADAY_SECONDS[interval]
    step = timedelta(seconds=seconds)
    now = datetime.now(UTC) if assembled_at is None else parse_observation_time(assembled_at)
    count = (end - start) // step
    if (not EPOCH <= start < boundary <= end <= now or not 6 <= count <= MAX_RESEARCH_CLOSES
            or any((clock - EPOCH) % step for clock in (start, end, boundary))):
        raise ValueError("require an aligned closed intraday window of 6..600000 bars and an interior or final training cutoff")
    last = end - step
    bars, files = [], []
    for year, month in study.months((start.year, start.month), (last.year, last.month)):
        name = f"{symbol}-{interval}-{year}-{month:02d}.zip"
        path = cache / interval / name
        url = f"{ARCHIVE}/{SPOT_PREFIX}{symbol}/{interval}/{name}"
        body, receipt = _checked_spot_archive(path, url, fetch_missing=fetch_missing)
        files.append(receipt)
        for row in _intraday_month_rows(body, name, year, month, seconds, start, end):
            if row["start_at"] != iso(start + len(bars) * step):
                raise ValueError("selected archive history contains a gap or duplicate")
            bars.append(row)
    if len(bars) != count:
        raise ValueError("selected archive history is incomplete")
    assembled = iso(datetime.now(UTC) if assembled_at is None else now)
    sample = digest(bars)
    manifest = {"schema": "binance-spot-intraday-archives/1", "instrument": symbol, "interval": interval,
                "start_at": iso(start), "end_at": iso(end), "train_end": iso(boundary), "assembled_at": assembled,
                "sample_sha256": sample, "files": files, "independent_source_verified": False,
                "point_in_time_availability_verified": False}
    source = {"provider": "binance-public-archive", "instrument": symbol, "interval_seconds": seconds,
              "retrieved_at": assembled, "evidence_ref": "binance-spot-archive:" + digest(manifest),
              "sample_sha256": sample}
    return {"source": source, "bars": bars, "train_end": iso(boundary)}, manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("fetch", help="Download the legacy daily universe")
    prepare = commands.add_parser("prepare-intraday", help="Prepare exact monthly spot research closes")
    prepare.add_argument("symbol")
    prepare.add_argument("interval", choices=tuple(INTRADAY_SECONDS))
    prepare.add_argument("--start", required=True)
    prepare.add_argument("--end", required=True)
    prepare.add_argument("--train-end", required=True)
    prepare.add_argument("--output", type=Path, required=True, help="New directory for input.json and manifest.json")
    prepare.add_argument("--cache", type=Path, default=CACHE)
    prepare.add_argument("--fetch-missing", action="store_true", help="Fetch only absent public archive/checksum files")
    args = parser.parse_args(argv)
    if args.command == "fetch":
        fetch(universe())
        return 0
    if args.output.exists():
        parser.error("study output already exists; preserve historical evidence")
    parameters, manifest = prepare_spot_intraday(args.symbol, args.interval, args.start, args.end, args.train_end,
                                                cache=args.cache, fetch_missing=args.fetch_missing)
    args.output.mkdir(parents=True, exist_ok=False)
    for name, payload in (("input.json", parameters), ("manifest.json", manifest)):
        with (args.output / name).open("x", encoding="utf-8", newline="\n") as file:
            json.dump(payload, file, indent=2, allow_nan=False)
            file.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
