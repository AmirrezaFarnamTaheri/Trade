"""Pure input boundary tests for the claim exposure contract."""

import json

import pytest

from gym.domain.model import strict_loads
from gym.services.claims.io import evaluate_claim_exposure_body, load_claim_request
from tests.claim_support import request


@pytest.mark.parametrize("text", ['{"value": 1e309}', '{"value": -1e309}', '[' * 65 + '0' + ']' * 65])
def test_claim_loader_rejects_overflow_and_excessive_nesting(tmp_path, text):
    path = tmp_path / "input.json"
    path.write_text(text)
    with pytest.raises(ValueError):
        load_claim_request(path)


def test_claim_loader_preserves_bounded_nesting_and_brackets_in_strings(tmp_path):
    path = tmp_path / "input.json"
    path.write_text('[' * 64 + '"[{}]"' + ']' * 64)
    value = load_claim_request(path)
    for _ in range(64):
        value = value[0]
    assert value == "[{}]"


@pytest.mark.parametrize("field", ["quantity_quanta", "numerator", "denominator"])
def test_claim_quantities_and_rational_marks_have_a_serializable_bound(field):
    body = request()
    row = body["holdings"][0]
    target = row if field == "quantity_quanta" else row["valuation"]
    target[field] = 1 << 1024
    with pytest.raises(ValueError, match="1024-bit"):
        evaluate_claim_exposure_body(body)


def test_maximum_bounded_quantity_and_mark_remain_exact_and_serializable():
    body = request()
    maximum = (1 << 1024) - 1
    body["holdings"][0]["quantity_quanta"] = maximum
    body["holdings"][0]["valuation"].update(numerator=maximum, denominator=1)
    result = evaluate_claim_exposure_body(body)
    assert result["holdings"][0]["declared_marked_gross_quanta"] == maximum * maximum
    assert json.loads(json.dumps(result, allow_nan=False)) == result


@pytest.mark.parametrize("number", ["1e309", "-1e309"])
def test_strict_json_rejects_float_overflow(number):
    with pytest.raises(ValueError):
        strict_loads('{"number":' + number + '}')
    assert strict_loads('{"number":1e3}') == {"number": 1000.0}


def test_claim_rejects_inputs_that_would_make_the_result_unserializable():
    body = request()
    body["holdings"][0]["quantity_quanta"] = 10 ** 3000
    body["holdings"][0]["valuation"].update(numerator=10 ** 3000, denominator=1)
    with pytest.raises(ValueError, match="1024-bit"):
        evaluate_claim_exposure_body(body)
