import json

from scripts.compare_replay_parity import (
    colliding_payload_names,
    compare,
    economic_digest,
    load_payload,
    main,
)


def write(path, payload, encoding="utf-8"):
    path.write_text(json.dumps(payload), encoding=encoding)
    return path


def base():
    return {
        "status": "OK",
        "generated_at_utc": "2026-12-05T00:00:00Z",
        "paper_engine": {"ending_nav": 953.62, "fills": 64, "fees_usdt": 4.35},
        "arms": [{"arm": "A", "ret_pct": -4.46}, {"arm": "B", "ret_pct": 0.0}],
    }


def test_runtime_timestamp_is_the_only_difference_between_repeated_runs(tmp_path):
    first = base()
    second = {**base(), "generated_at_utc": "2026-12-05T01:00:00Z"}
    payloads = {"run1": first, "run2": second}
    assert compare(payloads, ("generated_at_utc",))["differences"] == []
    assert economic_digest(first, ("generated_at_utc",)) == economic_digest(second, ("generated_at_utc",))
    assert economic_digest(first, ()) != economic_digest(second, ())


def test_changed_economic_field_is_reported_by_name(tmp_path):
    first = write(tmp_path / "a.json", base())
    second = base()
    second["paper_engine"]["ending_nav"] = 954.62
    write(tmp_path / "b.json", second)
    assert main([str(first), str(tmp_path / "b.json")]) == 1
    differences = compare({"run1": base(), "run2": second}, ("generated_at_utc",))["differences"]
    assert [row["field"] for row in differences] == ["paper_engine.ending_nav"]


def test_list_order_is_significant_and_indexed():
    reordered = base()
    reordered["arms"] = list(reversed(reordered["arms"]))
    differences = compare({"run1": base(), "run2": reordered}, ("generated_at_utc",))
    assert [row["field"] for row in differences["differences"]] == ["arms[0].arm", "arms[0].ret_pct",
                                                                   "arms[1].arm", "arms[1].ret_pct"]


def test_field_absent_from_one_payload_is_reported():
    shortened = base()
    del shortened["paper_engine"]["fills"]
    differences = compare({"run1": base(), "run2": shortened}, ("generated_at_utc",))["differences"]
    assert differences[0]["field"] == "paper_engine.fills"
    assert differences[0]["run2"] is None


def test_nested_runtime_key_is_ignored():
    other = base()
    other["paper_engine"]["generated_at_utc"] = "2026-12-05T02:00:00Z"
    assert compare({"run1": base(), "run2": other}, ("generated_at_utc",))["differences"] == []


def test_utf16_payload_is_read(tmp_path):
    path = write(tmp_path / "utf16.json", base(), encoding="utf-16")
    assert load_payload(path)["status"] == "OK"


def test_main_rejects_a_single_payload_and_non_object_json(tmp_path):
    path = write(tmp_path / "a.json", base())
    assert main([str(path)]) == 2
    (tmp_path / "list.json").write_text("[1, 2]", encoding="utf-8")
    assert main([str(path), str(tmp_path / "list.json")]) == 2


def test_main_returns_zero_for_parity_and_reports_every_digest(tmp_path, capsys):
    write(tmp_path / "a.json", base())
    write(tmp_path / "b.json", {**base(), "generated_at_utc": "2026-12-05T03:00:00Z"})
    assert main([str(tmp_path / "a.json"), str(tmp_path / "b.json")]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["economic_identical"] is True
    assert report["leaf_fields"] == 9
    assert set(report["economic_sha256"]) == {"a.json", "b.json"}


def test_utf8_bom_payload_matches_its_bom_free_twin(tmp_path, capsys):
    plain = write(tmp_path / "plain.json", base())
    bom = write(tmp_path / "bom.json", base(), encoding="utf-8-sig")
    assert bom.read_bytes().startswith(b"\xef\xbb\xbf")
    assert load_payload(bom) == base()
    assert main([str(plain), str(bom)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["differences"] == []
    assert report["economic_identical"] is True
    assert report["economic_sha256"]["bom.json"] == economic_digest(base(), ("generated_at_utc",))
    assert len(set(report["economic_sha256"].values())) == 1
    # Unchanged behaviour: the raw-byte digest still differs, because only decoding is BOM-aware.
    assert report["payload_sha256"]["plain.json"] != report["payload_sha256"]["bom.json"]


def test_utf8_bom_payload_with_a_real_difference_is_still_reported(tmp_path, capsys):
    changed = base()
    changed["paper_engine"]["ending_nav"] = 954.62
    first = write(tmp_path / "a.json", base())
    bom = write(tmp_path / "bom_b.json", changed, encoding="utf-8-sig")
    assert bom.read_bytes().startswith(b"\xef\xbb\xbf")
    assert main([str(first), str(bom)]) == 1
    report = json.loads(capsys.readouterr().out)
    assert [row["field"] for row in report["differences"]] == ["paper_engine.ending_nav"]
    assert report["differences"][0]["bom_b.json"] == 954.62
    assert report["economic_identical"] is False


def test_utf8_bom_does_not_soften_the_bad_input_controls(tmp_path):
    first = write(tmp_path / "a.json", base())
    (tmp_path / "bom_list.json").write_text("[1, 2]", encoding="utf-8-sig")
    assert (tmp_path / "bom_list.json").read_bytes().startswith(b"\xef\xbb\xbf")
    assert main([str(first), str(tmp_path / "bom_list.json")]) == 2


def test_duplicate_payload_path_is_refused_cleanly_instead_of_crashing(tmp_path, capsys):
    path = write(tmp_path / "replay.json", base())
    assert main([str(path), str(path)]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "Traceback" not in captured.err
    error = json.loads(captured.err)
    assert set(error) == {"error"}
    assert "'replay.json'" in error["error"]
    assert error["error"].count(str(path)) == 2


def test_different_files_sharing_a_basename_are_refused_by_their_paths(tmp_path, capsys):
    left, right = tmp_path / "left", tmp_path / "right"
    left.mkdir()
    right.mkdir()
    first = write(left / "replay.json", base())
    changed = base()
    changed["paper_engine"]["ending_nav"] = 954.62
    second = write(right / "replay.json", changed)

    assert colliding_payload_names([first, second]) == {"replay.json": [first, second]}
    assert main([str(first), str(second)]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "Traceback" not in captured.err
    error = json.loads(captured.err)["error"]
    assert "'replay.json'" in error
    assert str(first) in error and str(second) in error

    # Distinct basenames are still reportable, so the guard refuses duplicates only.
    assert colliding_payload_names([first, right / "other.json"]) == {}


def test_three_payloads_still_compare_when_their_names_differ(tmp_path, capsys):
    write(tmp_path / "run1.json", base())
    write(tmp_path / "run2.json", base())
    write(tmp_path / "run3.json", base())
    assert main([str(tmp_path / "run1.json"), str(tmp_path / "run2.json"), str(tmp_path / "run3.json")]) == 0
    report = json.loads(capsys.readouterr().out)
    assert set(report["payload_sha256"]) == {"run1.json", "run2.json", "run3.json"}
    assert set(report["economic_sha256"]) == {"run1.json", "run2.json", "run3.json"}
