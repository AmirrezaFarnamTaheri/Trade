"""Read the registered trial catalogue without loading evidence presentation."""

import re
from pathlib import Path

TRIAL_LOG = Path(__file__).resolve().parents[3] / "docs" / "trial-log.md"
# A registered trial: a lower-case hyphenated name, then the registration date.
REGISTERED_ROW = re.compile(r"\| [a-z0-9]+(?:-[a-z0-9]+)* \| \d{4}-\d{2}-\d{2} \|")


def _verdict(result: str) -> str:
    found = re.match(r"\*\*(PASS|FAIL|ABORTED|SUPERSEDED)([^*]*)\*\*", result)
    return "OPEN" if not found else "NARROW_PASS" if "narrowly" in found.group(2) else found.group(1)


def trials(path: Path = TRIAL_LOG) -> list[dict]:
    if not path.exists():
        return []
    rows = ([cell.strip() for cell in line.strip().strip("|").split("|")]
            for line in path.read_text(encoding="utf-8").splitlines() if REGISTERED_ROW.match(line))
    return [{"id": row[0], "registered": row[1], "hypothesis": row[2], "verdict": _verdict(row[5]),
             "probability": _final_probability(row[5])} for row in rows if len(row) == 6]


def _final_probability(result: str) -> float | None:
    """The probability from the last stage a trial reached: a held-out probability outranks a ranking score."""
    held = re.findall(r"probability[^0-9]{0,40}?([01]\.\d{3})", result)
    ranking = re.findall(r"deflated[^0-9]{0,40}?([01]\.\d{3})", result)
    return float(held[-1]) if held else float(ranking[0]) if ranking else None
