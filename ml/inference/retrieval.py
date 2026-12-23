"""Small lexical retrieval baseline for the internal domain training corpus only."""

import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from zipfile import ZipFile

from ml.data_preparation.sft import CPT, CPT_SHA

from .assets import ROOT, verify

STOP = set(
    "a an and are as at be by can could define do does explain for from has how i in is it "
    "may mean meaning of on or should the this to us we what when where which who why with would".split()
)


@dataclass(frozen=True)
class Source:
    file: str
    location: str
    quote: str
    year: int | None = None


def terms(text):
    return [token for token in re.findall(r"[a-z0-9]+", text.lower()) if token not in STOP]


def load_corpus():
    path = ROOT / "data/training" / CPT / "esg_cpt.zip"
    verify(path, CPT_SHA)
    with ZipFile(path) as archive:
        # Validation passages stay outside the interactive index.
        rows = [json.loads(line) for line in archive.read("domain_train.jsonl").splitlines()]
    return [
        Source(
            r["source_file"],
            f"page {r['page']}" if r["page"] else r["section"],
            r["text"],
        )
        for r in rows
    ]


class Index:
    """BM25 scoring with conservative query coverage and no tenant file access."""

    def __init__(self, sources):
        self.items = [(s, Counter(terms(s.quote))) for s in sources]
        self.df = Counter(k for _, counts in self.items for k in counts)
        self.avg = sum(c.total() for _, c in self.items) / max(len(self.items), 1) or 1

    def search(self, question, *, limit=2):
        tokens = terms(question)
        words = set(tokens)
        if not words:
            return []
        phrase = re.compile(r"\b" + r"\W+".join(tokens) + r"\b", re.I)
        definition = re.match(r"\s*(?:what (?:is|are)|define|explain)\b", question, re.I)
        weights = {
            w: math.log(1 + (len(self.items) - self.df[w] + 0.5) / (self.df[w] + 0.5))
            for w in words
        }
        hits = []
        for src, counts in self.items:
            matched = words.intersection(counts)
            if len(matched) < min(2, len(words)) or len(matched) * 2 < len(words):
                continue
            norm = 1.2 * (0.25 + 0.75 * counts.total() / self.avg)
            score = sum(weights[w] * counts[w] * 2.2 / (counts[w] + norm) for w in sorted(matched))
            # Prefer a definition over incidental references in lists and checklists.
            match = phrase.search(src.quote)
            if match and len(words) > 1:
                score *= 1.5
                if definition and match.start() < 5:
                    score *= 3
            if len(words) == 1 and f"({tokens[0]})" in src.quote.lower():
                score *= 3
            hits.append((score, src))
        hits.sort(key=lambda item: item[0], reverse=True)
        return [src for score, src in hits[:limit] if score >= 0.60 * hits[0][0]]
