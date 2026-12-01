"""Load retrieval evaluation cases and measure ranking quality."""

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Expected:
    """A relevant document and optional page number."""

    doc: str
    page: int | None = None


@dataclass(frozen=True)
class Case:
    """A question with its expected source references."""

    q: str
    expect: list[Expected]

    @property
    def answerable(self) -> bool:
        return bool(self.expect)


def load_cases(path: Path) -> list[Case]:
    """Load evaluation questions from a JSONL file."""

    cases = []

    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()

        if not line or "TODO" in line:
            continue

        row = json.loads(line)

        expected = [
            Expected(
                doc=item["doc"],
                page=item.get("page"),
            )
            for item in row["expect"]
        ]

        cases.append(
            Case(
                q=row["q"],
                expect=expected,
            )
        )

    return cases


def matches(expected: Expected, row: dict) -> bool:
    """Check whether a retrieved chunk matches an expected source."""

    source = " ".join(str(row.get(key) or "") for key in ("document", "url", "path")).casefold()

    if expected.doc.casefold() not in source:
        return False

    if expected.page is None:
        return True

    first = row.get("page_no")

    if first is None:
        return False

    last = row.get("page_end")

    if last is None:
        last = first

    return first <= expected.page <= last


def first_hit(case: Case, results: list[dict]) -> int:
    """Return the first relevant rank, or zero if not found."""

    for rank, row in enumerate(results, start=1):
        if any(matches(expected, row) for expected in case.expect):
            return rank

    return 0


def summarise(ranks: list[int], k: int = 5) -> dict[str, float]:
    """Calculate Hit@k and mean reciprocal rank."""

    if k < 1:
        raise ValueError("k must be at least 1")

    if not ranks:
        return {"hit": 0.0, "mrr": 0.0}

    hit = sum(1 <= rank <= k for rank in ranks) / len(ranks)

    mrr = sum(1.0 / rank if rank > 0 else 0.0 for rank in ranks) / len(ranks)

    return {
        "hit": hit,
        "mrr": mrr,
    }
