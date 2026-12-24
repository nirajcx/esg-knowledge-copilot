"""Shared English policy cues for routing and retrieval."""

import re

from ml.inference.retrieval import terms

ACTIVITY_ANCHORS = frozenset({"grid", "electricity", "diesel", "petrol", "lpg", "water", "waste"})

POLICY = re.compile(
    r"\b(?:polic(?:y|ies)|rules?|guidance|guidelines?|evidence|documentation|supporting records?|"
    r"requirements?|required|criteria|hierarchy|priority|precedence|approval|"
    r"choose|choosing|select(?:ion)?|prefer(?:red)?|appl(?:icable|y)|"
    r"should|must|how (?:to|do|does|are|is|can)|which sources?|"
    r"define|definition|explain|difference|meaning|why|what (?:is|are) (?:an? )?"
    r"emission factors?(?=\s*[?.]?$))\b",
    re.I,
)


def policy_terms(question):
    """A title may match 'selection policy' without describing the requested activity."""
    tokens = terms(question)
    # Obligations and definitions can span multiple topics. Reserve hard filtering
    # for explicit policy searches so a second document need not repeat the activity.
    if not {
        "policy",
        "policies",
        "selection",
        "choose",
        "choosing",
        "rules",
        "guidance",
        "select",
        "guidelines",
    }.intersection(tokens):
        return question, set()
    generic = {
        "our",
        "company",
        "policy",
        "policies",
        "selection",
        "choose",
        "choosing",
        "rules",
        "guidance",
        "select",
        "apply",
        "must",
        "please",
        "according",
        "applicable",
    }
    topics = [word for word in tokens if word not in generic]
    anchors = set(topics).intersection(ACTIVITY_ANCHORS)
    # Keep the original wording if stripping boilerplate leaves only a broad activity.
    if topics == tokens or not set(topics) - anchors:
        return question, anchors
    return " ".join(topics) or question, anchors
