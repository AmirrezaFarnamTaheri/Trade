"""Large close-history input preserves exact checked archive data and clocks."""
import hashlib
import io
import json
import zipfile
from datetime import UTC, datetime, timedelta

import pytest

from gym.domain.forecast_evaluation import project_intraday_closes
from gym.domain.model import iso
from gym.domain.strategy import digest
from scripts import binance_archive as archive

START = datetime(2024, 12, 31, 23, 15, tzinfo=UTC)
STEP = timedelta(minutes=15)
BOUNDARY = START + 3 * STEP
END = START + 6 * STEP
ASSEMBLED = "2025-02-01T00:00:00.000000Z"
CLOSE = "100.010000000000000000000001"


def kline(at, close=CLOSE):
    scale = 1000 if at.year < 2025 else 1_000_000
    opened = int(at.timestamp()) * scale
    return [str(opened), "100", "101", "99", close, "2", str(opened + 900 * scale - 1),
            "200", "2", "1", "100", "0"]


def write_month(cache, month, rows, *, header=False):
    folder = cache / "15m"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"BTCUSDT-15m-{month}.zip"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        csv = "\n".join(",".join(row) for row in rows) + "\n"
        if header:
            csv = "open_time,open,high,low,close,volume,close_time,quote_volume,trades,taker_base,taker_quote,ignore\n" + csv
        zf.writestr(path.stem + ".csv", csv)
    body = buffer.getvalue()
    path.write_bytes(body)
    path.with_suffix(".zip.CHECKSUM").write_text(f"{hashlib.sha256(body).hexdigest()}  {path.name}\n", encoding="ascii")
    return path


@pytest.fixture
def cached(tmp_path):
    write_month(tmp_path, "2024-12", [kline(START + i * STEP) for i in range(3)])
    write_month(tmp_path, "2025-01", [kline(BOUNDARY + i * STEP) for i in range(3)], header=True)
    return tmp_path


def prepare(cache, **kwargs):
    return archive.prepare_spot_intraday("BTCUSDT", "15m", iso(START), iso(END), iso(BOUNDARY),
                                         cache=cache, assembled_at=ASSEMBLED, **kwargs)


def test_exact_history_and_manifest_across_timestamp_unit_change(cached):
    parameters, manifest = prepare(cached)
    source, bars = parameters["source"], parameters["bars"]
    assert len(bars) == 6 and all(row["close"] == CLOSE for row in bars)
    assert bars[2]["end_at"] == bars[3]["start_at"] == iso(BOUNDARY)
    assert source["sample_sha256"] == digest(bars)
    assert source["evidence_ref"] == "binance-spot-archive:" + digest(manifest)
    assert manifest["sample_sha256"] == source["sample_sha256"]
    assert manifest["assembled_at"] == source["retrieved_at"] == ASSEMBLED
    assert not manifest["independent_source_verified"] and not manifest["point_in_time_availability_verified"]
    assert [row["name"] for row in manifest["files"]] == ["BTCUSDT-15m-2024-12.zip", "BTCUSDT-15m-2025-01.zip"]
    for row in manifest["files"]:
        assert row["sha256"] == hashlib.sha256((cached / "15m" / row["name"]).read_bytes()).hexdigest()
    assert project_intraday_closes(**parameters, horizon_steps=1) == (source, bars)


@pytest.mark.parametrize("kind", ["checksum", "name", "gap", "duplicate", "order", "close_time", "unit", "price", "partial"])
def test_rejects_bad_archive_evidence(cached, kind):
    path = cached / "15m/BTCUSDT-15m-2025-01.zip"
    rows = [kline(BOUNDARY + i * STEP) for i in range(3)]
    if kind == "checksum":
        path.write_bytes(path.read_bytes() + b"modified")
    elif kind == "name":
        sidecar = path.with_suffix(".zip.CHECKSUM")
        sidecar.write_text(sidecar.read_text().replace(path.name, "other.zip"), encoding="ascii")
    else:
        if kind == "gap":
            rows.pop(1)
        elif kind == "duplicate":
            rows.insert(1, rows[0])
        elif kind == "order":
            rows[1], rows[2] = rows[2], rows[1]
        elif kind == "close_time":
            rows[0][6] = str(int(rows[0][6]) + 1)
        elif kind == "unit":
            rows[0][0] = str(int(rows[0][0]) // 1000)
        elif kind == "price":
            rows[0][4] = "NaN"
        else:
            rows.pop()
        write_month(cached, "2025-01", rows)
    with pytest.raises(ValueError):
        prepare(cached)


def test_missing_cached_archive_or_sidecar_fails_without_network(cached, monkeypatch):
    monkeypatch.setattr(archive, "get", lambda url: pytest.fail("offline preparation must not fetch"))
    (cached / "15m/BTCUSDT-15m-2025-01.zip.CHECKSUM").unlink()
    with pytest.raises(FileNotFoundError):
        prepare(cached)


def test_fetch_missing_reuses_verified_cache_and_keeps_checksums(cached, tmp_path, monkeypatch):
    responses = {path.name: path.read_bytes() for path in (cached / "15m").iterdir()}
    target = tmp_path / "download"
    calls = []

    def get(url):
        calls.append(url)
        return responses[url.rsplit("/", 1)[-1]]

    monkeypatch.setattr(archive, "get", get)
    first = prepare(target, fetch_missing=True)
    assert len(calls) == 4
    assert prepare(target, fetch_missing=True) == first
    assert len(calls) == 4
    assert set((target / "15m").iterdir()) == {target / "15m" / name for name in responses}


def test_fetch_does_not_keep_bad_download(cached, tmp_path, monkeypatch):
    responses = {path.name: path.read_bytes() for path in (cached / "15m").iterdir()}
    name = "BTCUSDT-15m-2024-12.zip"
    responses[name] += b"bad"
    monkeypatch.setattr(archive, "get", lambda url: responses[url.rsplit("/", 1)[-1]])
    target = tmp_path / "download"
    with pytest.raises(ValueError, match="checksum"):
        prepare(target, fetch_missing=True)
    assert not (target / "15m" / name).exists()
    assert not (target / "15m" / (name + ".CHECKSUM")).exists()


@pytest.mark.parametrize(("start", "end", "train_end"), [
    (iso(START + timedelta(seconds=1)), iso(END), iso(BOUNDARY)),
    (iso(START), iso(END), iso(START)),
    (iso(START), iso(END), iso(BOUNDARY + timedelta(seconds=1))),
    ("2000-01-01T00:00:00Z", "2025-01-01T00:00:00Z", "2024-01-01T00:00:00Z"),
])
def test_window_bounds_precede_archive_access(tmp_path, monkeypatch, start, end, train_end):
    monkeypatch.setattr(archive, "get", lambda url: pytest.fail("invalid window must not fetch"))
    with pytest.raises(ValueError):
        archive.prepare_spot_intraday("BTCUSDT", "15m", start, end, train_end,
                                      cache=tmp_path, assembled_at=ASSEMBLED, fetch_missing=True)


def test_cli_preserves_input_manifest_and_refuses_overwrite(cached, tmp_path, monkeypatch):
    monkeypatch.setattr(archive, "get", lambda url: pytest.fail("cached input must not fetch"))
    output = tmp_path / "study"
    args = ["prepare-intraday", "BTCUSDT", "15m", "--start", iso(START), "--end", iso(END),
            "--train-end", iso(BOUNDARY), "--cache", str(cached), "--output", str(output)]
    assert archive.main(args) == 0
    parameters = json.loads((output / "input.json").read_text())
    manifest = json.loads((output / "manifest.json").read_text())
    assert parameters["source"]["evidence_ref"] == "binance-spot-archive:" + digest(manifest)
    with pytest.raises(SystemExit) as exc:
        archive.main(args)
    assert exc.value.code == 2
