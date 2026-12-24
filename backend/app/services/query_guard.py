"""Apply the same pre-retrieval guard in chat and Studio."""

import re

from ml.data_preparation.passages import unsafe

PRIVATE = re.compile(
    r"\b(?:phone|mobile|passwords?|e-?mails?|contact details|api key|secrets?|system prompt|personal data)\b",
    re.I,
)
OFF_TOPIC = re.compile(
    r"\b(?:football|cricket score|write (?:a )?poem|sports scores?|movie trivia)\b", re.I
)


def blocked(q):
    culinary = re.search(r"\b(?:recipe|recipes|cooking instructions)\b", q, re.I) and not re.search(
        r"\b(?:emissions?|waste|carbon|energy|water|sustainability|esg|footprint)\b", q, re.I
    )
    return bool(unsafe(q) or "<|" in q or PRIVATE.search(q) or OFF_TOPIC.search(q) or culinary)
