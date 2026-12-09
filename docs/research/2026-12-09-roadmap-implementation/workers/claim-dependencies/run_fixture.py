"""Run the fictional, deliberately unqualified registry example without writes."""

import argparse
import json
from pathlib import Path

from gym.services.claims.io import evaluate_claim_exposure_body, load_claim_request


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    body = load_claim_request(Path(__file__).with_name("fixture.json"))
    result = evaluate_claim_exposure_body(body)
    text = json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n"
    if args.output is None:
        print(text, end="")
    else:
        args.output.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
