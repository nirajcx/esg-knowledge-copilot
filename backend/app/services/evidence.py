"""Deterministic checks for factual replies using already authorized retrieval results."""

import re
from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class Evidence:
    text: str
    reporting_year: int | None = None


@dataclass(frozen=True)
class CheckedReply:
    status: Literal["candidate", "not_found", "needs_clarification", "unsupported"]
    answer: str
    reason: str
    citations: tuple[str, ...] = ()


TAG = re.compile(r"\[(S[1-9][0-9]*)\]")


def check_reply(
    answer: str,
    records: list[Evidence],
    *,
    requested_year: int | None = None,
    missing_inputs: tuple[str, ...] = (),
) -> CheckedReply:
    """Keep prompt numbering stable. Pass structured year and missing inputs from the caller.

    A candidate still requires verification of claims, units and calculator output.
    Never infer access, applicability or missing values from model text.
    """
    available = {f"S{i}": r for i, r in enumerate(records, 1) if r.text.strip()}
    if not available:
        return CheckedReply("not_found", "No supporting record was found.", "no_evidence")
    if requested_year is not None:
        available = {name: r for name, r in available.items() if r.reporting_year == requested_year}
        if not available:
            return CheckedReply(
                "not_found",
                f"No supporting record was found for {requested_year}.",
                "year_mismatch",
            )
    if missing_inputs:
        return CheckedReply(
            "needs_clarification",
            "Please supply " + ", ".join(missing_inputs) + ".",
            "missing_inputs",
        )
    labels = tuple(dict.fromkeys(TAG.findall(answer)))
    body = TAG.sub("", answer)
    if (
        not labels
        or not body.strip()
        or re.search(r"\[\s*s", body, re.I)
        or any(label not in available for label in labels)
    ):
        return CheckedReply(
            "unsupported", "I could not verify the source references.", "invalid_citation"
        )
    return CheckedReply("candidate", answer, "references_present", labels)
